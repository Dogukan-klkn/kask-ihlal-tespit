import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from eval_system import box_at, drop_repeats, link, parse_helmet_label, rates, score_source, totals, union_box  # noqa: E402
from replay_edge import sample_frames  # noqa: E402

CFG = {"match": {"iou_min": 0.5, "lookback_seconds": 1.0, "min_visible_frames": 5, "near_head_px": 32, "near_box_px": 200}}


def test_label_codes():
    assert parse_helmet_label("DHelmet") == (1, 0)
    assert parse_helmet_label("DNoHelmetP0NoHelmetP1Helmet") == (3, 2)
    with pytest.raises(ValueError):
        parse_helmet_label("DHelmetX")


def test_sample_frames_keeps_the_rate():
    assert sample_frames(10, 25, 25) == list(range(10))
    assert sample_frames(25, 25, 12.5) == list(range(0, 25, 2))
    assert len(sample_frames(250, 25, 15)) == 150 and len(sample_frames(250, 25, 10)) == 100


def test_box_interpolation_and_gap():
    u = {"frames": [0, 5, 30], "boxes": [(0, 0, 10, 10), (10, 0, 20, 10), (50, 0, 60, 10)]}
    assert box_at(u, 1, 10) == (2, 0, 12, 10) and box_at(u, 5, 10) == (10, 0, 20, 10)
    assert box_at(u, 12, 10) is None and box_at(u, 31, 10) is None


def test_link_needs_a_majority_of_frames():
    a = {"frames": [1, 2, 3, 4], "boxes": [(0, 0, 10, 10)] * 4}
    b = {"frames": [1, 2, 3, 4], "boxes": [(100, 0, 110, 10)] * 4}
    assert link({f: (1, 0, 11, 10) for f in (1, 2, 3)}, [b, a], 0.5, 3) == 1
    assert link({1: (0, 0, 10, 10), 2: (50, 0, 60, 10), 3: (50, 0, 60, 10)}, [a, b], 0.5, 3) is None


def test_rates_and_totals():
    z = dict(positives=4, negatives=10, tp=2, fa_clean=1, fa_unlabelled=1, on_unknown=0, duplicates=1, counted=2, riders_ok=1, violators_ok=2)
    r = rates(totals([z, z]))
    assert (r["recall"], r["false_alarm_rate"], r["precision"], r["rider_count_acc"]) == (0.5, 0.1, 0.5, 0.5)
    assert union_box([(0, 5, 10, 20), (2, 0, 8, 6)]) == (0, 0, 10, 20)


def clip(head: str, n: int = 12, tid: int = 1) -> dict:
    d = [["motorcycle", 0.9, [100, 200, 200, 400], tid], ["rider", 0.9, [110, 100, 190, 350], None], [head, 0.9, [130, 100, 170, 140], None]]
    return {"source": "c", "set": "helmet", "size": [640, 480], "fps": 10, "frames": [{"f": i + 1, "t": i / 10, "d": d} for i in range(n)]}


def unit(gt: str) -> dict:
    return {"id": "u", "frames": list(range(1, 13)), "boxes": [(100, 100, 200, 400)] * 12, "gt": gt, "near": True,
            "riders": 1, "violators": int(gt == "positive")}


def edge_cfg():
    pytest.importorskip("pydantic")
    from eval_system import edge_config
    return edge_config({"edge_config": "edge/config/cam01.yaml"}, 10,
                       {"window_seconds": 0.45, "min_positive_ratio": 0.7, "min_frames": 5, "no_helmet_mean_conf_min": 0.6})


def test_chain_scores_hit_miss_and_false_alarm():
    e = edge_cfg()
    s, rows = score_source(clip("no_helmet"), [unit("positive")], e, CFG)
    assert s["groups"]["all"]["tp"] == 1 and s["groups"]["all"]["violators_ok"] == 1 and rows[0]["kind"] == "positive"
    assert score_source(clip("no_helmet"), [unit("negative")], e, CFG)[0]["groups"]["all"]["fa_clean"] == 1
    s, rows = score_source(clip("helmet"), [unit("positive")], e, CFG)
    assert not rows and s["reasons"] == {"only helmet seen": 1}
    assert score_source(clip("no_helmet"), [], e, CFG)[0]["groups"]["all"]["fa_unlabelled"] == 1


def test_track_id_change_gives_a_duplicate_not_a_second_hit():
    c = clip("no_helmet", 6)
    later = clip("no_helmet", 12, tid=2)["frames"][6:]
    c["frames"] += later
    g = score_source(c, [unit("positive")], edge_cfg(), CFG)[0]["groups"]["all"]
    assert (g["tp"], g["duplicates"]) == (1, 1)


def test_rule_cannot_fire_below_the_frame_limit():
    c = clip("no_helmet")
    for i, fr in enumerate(c["frames"]):
        fr["t"] = i / 8   # 8 FPS: only 4 frames fit in 0.45 s, min_frames is 5
    assert score_source(c, [unit("positive")], edge_cfg(), CFG)[0]["groups"]["all"]["tp"] == 0


def test_tracking_modes_on_a_fast_small_head():
    pytest.importorskip("ultralytics")
    from tracking import track_frames
    names = ["motorcycle", "bicycle", "rider", "helmet", "no_helmet", "plate"]
    # 30 px per frame: the vehicle box still overlaps itself, the 20 px head does not
    frames = [{"f": i, "t": i / 10, "d": [["motorcycle", 0.9, [100 + 30 * i, 200, 250 + 30 * i, 400]],
                                          ["no_helmet", 0.8, [160 + 30 * i, 100, 180 + 30 * i, 120]]]} for i in range(8)]
    out = {m: track_frames(frames, [640, 480], names, m) for m in ("edge", "keep_all", "vehicles")}
    heads = {m: sum(d[0] == "no_helmet" for fr in o[1:] for d in fr["d"]) for m, o in out.items()}
    assert heads == {"edge": 0, "keep_all": 7, "vehicles": 7}
    assert len({d[3] for fr in out["vehicles"] for d in fr["d"] if d[0] == "motorcycle"}) == 1
    assert out["vehicles"][5]["d"][0][2] == frames[5]["d"][0][2]   # the detector's own box


def track(x0: float, f0: int, n: int, h: float = 100) -> dict:
    return {f0 + i: {"t": (f0 + i) / 10, "box": (x0 + 10 * i, 0, x0 + 10 * i + 80, h)} for i in range(n)}


def test_drop_repeats_merges_a_continued_track_only():
    tracks = {1: track(0, 0, 10), 2: track(110, 11, 10), 3: track(600, 11, 10), 4: track(110, 11, 10, h=40), 5: track(110, 60, 10)}
    ev = [{"track": t, "t": 9.0} for t in (1, 2, 3, 4, 5)]
    # 2 continues 1; 3 is elsewhere; 4 has another size; 5 starts 5 s later
    assert [e["track"] for e in drop_repeats(ev, tracks, 1.0, 0.5, 0.6)] == [1, 3, 4, 5]
    assert len(drop_repeats(ev, tracks, 0.1, 0.5, 0.6)) == 5


def test_surplus_heads_are_attributed():
    from analyze_events import surplus_causes
    from eval_system import merge_heads, mode
    own = {"frames": [1], "boxes": [(0, 0, 100, 300)]}
    other = {"frames": [1], "boxes": [(200, 0, 300, 300)]}
    a = ("no_helmet", 0.9, (20, 10, 60, 50))
    twice = ("helmet", 0.6, (22, 10, 62, 50))
    neighbour = ("no_helmet", 0.8, (230, 10, 270, 50))
    assert merge_heads([twice, a], 0.5) == [a]
    c = surplus_causes([a, twice, neighbour], 1, own, [other], 1, 0.5)
    assert c["same head twice"] == 1 and c["neighbour"] == 1 and sum(c.values()) == 2
    assert mode([1, 1, 2, 2, 1]) == 1 and mode([1, 2]) == 2


def test_repeat_variants_side_by_side_and_chain():
    two = {1: track(0, 0, 10), 2: {f: {**fr, "box": tuple(v + 60 * (i % 2 == 0) for i, v in enumerate(fr["box"]))} for f, fr in track(0, 0, 10).items()}}
    ev = [{"track": 1, "t": 0.5}, {"track": 2, "t": 0.6}]
    assert len(drop_repeats(ev, two, 1.0, 1.0, 0.6, "near")) == 1   # the plain rule merges two motorcycles riding side by side
    assert len(drop_repeats(ev, two, 1.0, 1.0, 0.6, "apart")) == 2
    # 1 -> 2 -> 3 with a violation on 1 and 3 only: the gap from 1 to 3 is too long, the chain is not
    three = {1: track(0, 0, 10), 2: track(110, 11, 15), 3: track(270, 27, 10)}
    ev = [{"track": 1, "t": 0.5}, {"track": 3, "t": 3.0}]
    assert len(drop_repeats(ev, three, 1.0, 0.5, 0.6, "apart")) == 2
    assert len(drop_repeats(ev, three, 1.0, 0.5, 0.6, "chain")) == 1


def test_final_counts_merge_heads_and_use_the_mode():
    from eval_system import final_counts
    a, b = (0, 0, 10, 10), (30, 0, 40, 10)
    two_boxes = [("no_helmet", 0.9, a), ("helmet", 0.5, (1, 0, 11, 10))]
    fr = {i: {"t": i / 10, "heads": two_boxes, "no": 0.9} for i in range(4)}
    fr[1]["heads"] = two_boxes + [("no_helmet", 0.8, b)]      # a neighbour's head in one frame only
    assert final_counts(fr, 0.3, 0.45, 0.5) == (1, 1)
    # a no_helmet box hidden under a surer helmet box still leaves at least one violator
    assert final_counts({0: {"t": 0, "heads": [("helmet", 0.9, a), ("no_helmet", 0.7, a)], "no": 0.7}}, 0, 0.45, 0.5) == (1, 1)


def test_live_events_are_paired_one_to_one():
    from compare_live import pair_events, source_index
    box, far = (0, 0, 10, 10), (100, 0, 110, 10)
    a = [{"t": 1.0, "box": box}, {"t": 1.2, "box": box}, {"t": 5.0, "box": far}]
    b = [{"t": 1.1, "box": box}, {"t": 5.1, "box": box}]
    assert pair_events(a, b, 0.5, 0.5) == 1
    assert pair_events(a, [{"t": 4.0, "box": far}], 0.5, 0.5, shift=1.0) == 1
    assert source_index(61.0, 0.0, 60.0, 600) == 10 and source_index(59.99, 0.0, 60.0, 600) == 599


def test_video_position_is_found_from_detection_counts():
    from compare_live import find_offset
    video = [(7 * k * k) % 13 for k in range(50)]
    times = [k * 0.1 for k in range(120)]
    counts = [video[int(t * 10 + 23.5 + 1e-9) % 50] for t in times]
    offset, diff = find_offset(times, counts, video, 10.0)
    assert diff == 0 and abs(offset - 2.35) < 0.06


def test_offline_decide_switches_the_edge_repeat_rule_on_and_off():
    # one motorcycle whose track id changes after a short loss: two violations without the rule, one with it
    pytest.importorskip("pydantic")
    from types import SimpleNamespace
    from eval_system import decide, edge_config, load_config, prepare
    cfg = load_config("ml/configs/system_eval.yaml")
    ecfg = edge_config(cfg, 10, {"window_seconds": 0.45, "min_positive_ratio": 0.5, "min_frames": 3, "no_helmet_mean_conf_min": 0.7})
    frames = []
    for k in range(30):
        tid = 1 if k < 12 else 2
        if k in (12, 13):
            continue
        x = 100 + 5 * k
        frames.append({"f": k, "t": k / 10, "d": [["motorcycle", 0.9, [x, 300, x + 120, 420], tid],
                                                   ["rider", 0.9, [x + 10, 200, x + 110, 400], None],
                                                   ["no_helmet", 0.9, [x + 40, 200, x + 80, 240], None]]})
    cache = {"size": [1280, 720], "frames": frames}
    prep = prepare(cache, ecfg)
    assert len(decide(cache, prep, ecfg)) == 2
    assert len(decide(cache, prep, ecfg, repeats=True)) == 1
