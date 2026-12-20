"""Decision rule details (6.5, decisions 57 and 91): seconds window, min_frames / ratio, the two
thresholds, class vote, frame drops, once per track."""
import pytest

from app.config import DecisionConfig
from app.rules.helmet_rule import HelmetRule, merge_heads, mode, person_counts, required_positive_frames, window_can_fire
from app.association import Detection
from tests.conftest import Pipeline, moto

# The shipped config (decision 91): window 0.45 s, ratio 0.50, min_frames 3, mean conf 0.70,
# target_fps 15 (7 frames fit).
NEG = moto(1, heads=())


def test_min_frames_needed_and_window_need_not_be_full(pipeline):
    # n < min_frames: 2 positive frames out of 2 are not enough; the 3rd triggers with n = 3 < 7.
    assert pipeline.run([moto(1)] * 2) == []
    res = pipeline.step(moto(1))
    assert len(res) == 1 and res[0].violation_type == "HELMET" and res[0].track_id == 1
    assert res[0].details["decision"] == {"window": 3, "positive_frames": 3, "required": 3,
                                          "window_seconds": 0.45, "mean_conf": 0.9}


def test_frame_drops_shrink_the_window_but_keep_the_ratio(pipeline):
    """A missed frame removes one frame from n instead of counting as negative."""
    seq = [moto(1), moto(1), [], moto(1)]  # 3 seen in 4 frame slots
    assert len(pipeline.run(seq)) == 1
    assert pipeline.results[0].details["decision"]["window"] == 3


def test_heavy_frame_drops_never_reach_min_frames(pipeline):
    """Seen in every 4th frame (3.75 FPS effective): at most 2 frames fit in 0.45 s."""
    frames = []
    for _ in range(10):
        frames += [moto(1), [], [], []]
    assert pipeline.run(frames) == []
    assert len(pipeline.registry.get(1).window) == 2


def test_every_third_frame_still_decides(pipeline):
    """5 FPS effective: 3 frames fit, enough for min_frames 3 (the interim rule needed ~8.9 FPS)."""
    frames = []
    for _ in range(3):
        frames += [moto(1), [], []]
    assert len(pipeline.run(frames)) == 1


def test_frame_exactly_window_seconds_old_is_outside(cfg):
    """t_now - t < window_seconds: the boundary frame is excluded (not <=)."""
    cfg.camera.target_fps = 10.0
    cfg.decision.window_seconds = 0.5      # frames every 0.1 s: 5 frames fit, the 6th back is at 0.5
    p = Pipeline(cfg)
    p.run([NEG] * 6)
    assert [o.frame_idx for o in p.registry.get(1).window] == [1, 2, 3, 4, 5]


def test_ratio_dominates_in_a_long_window(cfg):
    """With n = 15 the ratio, not min_frames, sets the requirement: ceil(0.50 * 15) = 8."""
    cfg.decision.window_seconds = 1.0
    p = Pipeline(cfg)
    neg = moto(1, heads=(("helmet", 0.9),))
    # 15 negative frames fill the window, then positives arrive one by one.
    assert p.run([neg] * 15) == []
    res = [p.step(moto(1)) for _ in range(8)]
    assert [len(r) for r in res] == [0] * 7 + [1]
    assert res[-1][0].details["decision"]["required"] == 8


@pytest.mark.parametrize("n,expected", [(0, 3), (1, 3), (6, 3), (7, 4), (15, 8), (10, 5)])
def test_required_positive_frames(cfg, n, expected):
    assert required_positive_frames(cfg.decision, n) == expected


@pytest.mark.parametrize("fps,ok", [(15.0, True), (4.5, True), (4.4, False), (2.0, False), (0.0, False)])
def test_window_can_fire_depends_on_processing_fps(cfg, fps, ok):
    """0.45 s holds ceil(0.45 * fps) frames: below ~4.4 FPS fewer than 3 fit."""
    assert window_can_fire(cfg.decision, fps) is ok


def test_negative_frames_inside_window(pipeline):
    """3 of 6 positive (three frames with the head hidden) is a violation."""
    seq = [moto(1), NEG, moto(1), NEG, NEG, moto(1)]
    assert len(pipeline.run(seq)) == 1
    assert pipeline.results[0].details["decision"] == {"window": 6, "positive_frames": 3, "required": 3,
                                                       "window_seconds": 0.45, "mean_conf": 0.9}


def test_too_few_positives_in_the_window(pipeline):
    """One positive in every four frames: no 0.45 s window (7 frames at 15 FPS) holds 3 of them."""
    seq = [moto(1), NEG, NEG, NEG] * 5
    assert pipeline.run(seq) == []


def test_one_violation_per_track(pipeline):
    assert len(pipeline.run([moto(1)] * 30)) == 1


def test_counting_and_mean_thresholds_are_separate(pipeline):
    """Heads counted at 0.25 but averaging below 0.70 do not produce a violation."""
    assert pipeline.run([moto(1, heads=(("no_helmet", 0.65),))] * 10) == []
    # The same heads are still counted: rider_count is 1 in every frame.
    state = pipeline.registry.get(1)
    assert all(o.rider_count == 1 and o.no_helmet_count == 1 for o in state.window)


def test_heads_below_head_count_conf_are_not_counted(pipeline):
    assert pipeline.run([moto(1, heads=(("no_helmet", 0.20),))] * 10) == []
    assert all(o.rider_count == 0 for o in pipeline.registry.get(1).window)


def test_mean_uses_the_strongest_no_helmet_head_per_frame(pipeline):
    # Two no_helmet heads per frame: 0.9 and 0.3 -> per-frame value 0.9, mean 0.9.
    res = pipeline.run([moto(1, heads=(("no_helmet", 0.9), ("no_helmet", 0.3)))] * 5)
    assert res[0].details["decision"]["mean_conf"] == 0.9
    assert res[0].details["violator_count"] == 2


def test_undecided_vehicle_class_gives_no_violation(pipeline):
    # 3 of 5 frames motorcycle = 0.6 < 0.70: undecided, so silent.
    seq = [moto(1), moto(1, cls="bicycle"), moto(1), moto(1, cls="bicycle"), moto(1)]
    assert pipeline.run(seq) == []
    # Once the vote settles on motorcycle the violation follows.
    assert len(pipeline.run([moto(1)] * 3)) == 1  # 6/8 = 0.75


def test_evidence_frame_is_the_clearest_positive_frame(pipeline):
    confs = [0.7, 0.95, 0.8]
    res = pipeline.run([moto(1, heads=(("no_helmet", c),)) for c in confs])
    assert res[0].evidence_frame_idx == 1
    assert res[0].frame_idx == 2
    assert res[0].details["heads"] == [{"label": "no_helmet", "conf": 0.95,
                                        "bbox": [35, 185, 65, 215], "position": None}]


def test_rule_requires_resolved_head_count_conf(cfg):
    d = cfg.decision.model_copy(update={"head_count_conf": None})
    with pytest.raises(ValueError, match="head_count_conf"):
        HelmetRule(d)
    with pytest.raises(Exception):
        DecisionConfig(window_seconds=0.45, min_positive_ratio=0.5, min_frames=3,
                       no_helmet_mean_conf_min=0.7, vehicle_class_ratio=0.7)  # decision 92/93 keys missing


# ---------------------------------------------------------------- person counts (decision 93)

def head(cls, conf, x, y=0.0, size=30.0):
    return Detection(cls, conf, (x, y, x + size, y + size))


def test_mode_ties_go_to_the_larger_value():
    assert mode([1, 2, 2, 1]) == 2 and mode([3]) == 3 and mode([1, 1, 2]) == 1


def test_merge_heads_keeps_the_most_confident_box_and_label():
    heads = (head("helmet", 0.6, 0), head("no_helmet", 0.8, 3), head("helmet", 0.9, 100))
    out = merge_heads(heads, 0.5)
    assert [(h.cls, h.conf) for h in out] == [("helmet", 0.9), ("no_helmet", 0.8)]
    assert len(merge_heads(heads, 0.95)) == 3   # IoU of the first two is ~0.82


class Obs:
    def __init__(self, *heads):
        self.heads = heads
        self.no_helmet_count = sum(h.cls == "no_helmet" for h in heads)


def test_person_counts_mode_over_window_and_violators_over_positive_frames():
    a, b, c = head("no_helmet", 0.9, 0), head("helmet", 0.9, 100), head("no_helmet", 0.9, 200)
    window = [Obs(a, b), Obs(a, b), Obs(b), Obs(a, b, c)]
    # riders: counts 2, 2, 1, 3 -> 2; violators over the 3 positive frames: 1, 1, 2 -> 1
    assert person_counts(window, 0.5) == (2, 1)


def test_person_counts_riders_never_below_violators():
    a, b = head("no_helmet", 0.9, 0), head("no_helmet", 0.9, 100)
    assert person_counts([Obs(a, b), Obs(a, b), Obs(), Obs(), Obs()], 0.5) == (2, 2)


def test_violators_at_least_one_when_merging_flips_the_label():
    # A no_helmet box under a more confident helmet box: positive frame, but merged count 0 -> 1.
    window = [Obs(head("no_helmet", 0.7, 0), head("helmet", 0.9, 2))] * 3
    assert person_counts(window, 0.5) == (1, 1)
