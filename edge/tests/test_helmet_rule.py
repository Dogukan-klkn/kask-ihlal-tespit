"""Decision rule details (6.5, decision 57): seconds window, min_frames / ratio, the two
thresholds, class vote, frame drops, once per track."""
import pytest

from app.config import DecisionConfig
from app.rules.helmet_rule import HelmetRule, required_positive_frames, window_can_fire
from tests.conftest import Pipeline, moto

# The shipped config: window 0.45 s, ratio 0.70, min_frames 5, target_fps 15 (7 frames fit).


def test_min_frames_needed_and_window_need_not_be_full(pipeline):
    # n < min_frames: 4 positive frames out of 4 are not enough; the 5th triggers with n = 5 < 7.
    assert pipeline.run([moto(1)] * 4) == []
    res = pipeline.step(moto(1))
    assert len(res) == 1 and res[0].violation_type == "HELMET" and res[0].track_id == 1
    assert res[0].details["decision"] == {"window": 5, "positive_frames": 5, "required": 5,
                                          "window_seconds": 0.45, "mean_conf": 0.9}


def test_frame_drops_shrink_the_window_but_keep_the_ratio(pipeline):
    """A missed frame removes one frame from n instead of counting as negative."""
    seq = [moto(1), moto(1), [], moto(1), moto(1), moto(1)]  # 5 seen in 6 frame slots
    assert len(pipeline.run(seq)) == 1
    assert pipeline.results[0].details["decision"]["window"] == 5


def test_heavy_frame_drops_never_reach_min_frames(pipeline):
    """Seen in every other frame (7.5 FPS effective): at most 4 frames fit in 0.45 s."""
    frames = []
    for _ in range(10):
        frames.append(moto(1))
        frames.append([])
    assert pipeline.run(frames) == []
    assert len(pipeline.registry.get(1).window) == 4


def test_frame_exactly_window_seconds_old_is_outside(cfg):
    """t_now - t < window_seconds: the boundary frame is excluded (not <=)."""
    cfg.camera.target_fps = 10.0
    cfg.decision.window_seconds = 0.5      # frames every 0.1 s: 5 frames fit, the 6th back is at 0.5
    p = Pipeline(cfg)
    p.run([moto(1)] * 6)
    assert [o.frame_idx for o in p.registry.get(1).window] == [1, 2, 3, 4, 5]


def test_ratio_dominates_in_a_long_window(cfg):
    """With n = 15 the ratio, not min_frames, sets the requirement: ceil(0.70 * 15) = 11."""
    cfg.decision.window_seconds = 1.0
    p = Pipeline(cfg)
    neg = moto(1, heads=(("helmet", 0.9),))
    # 15 negative frames fill the window, then positives arrive one by one.
    assert p.run([neg] * 15) == []
    res = [p.step(moto(1)) for _ in range(11)]
    assert [len(r) for r in res] == [0] * 10 + [1]
    assert res[-1][0].details["decision"]["required"] == 11


@pytest.mark.parametrize("n,expected", [(0, 5), (1, 5), (7, 5), (8, 6), (15, 11), (10, 7)])
def test_required_positive_frames(cfg, n, expected):
    assert required_positive_frames(cfg.decision, n) == expected


@pytest.mark.parametrize("fps,ok", [(15.0, True), (8.9, True), (8.8, False), (5.0, False), (0.0, False)])
def test_window_can_fire_depends_on_processing_fps(cfg, fps, ok):
    """0.45 s holds ceil(0.45 * fps) frames: below ~8.9 FPS fewer than 5 fit (ML note, decision 58)."""
    assert window_can_fire(cfg.decision, fps) is ok


def test_negative_frames_inside_window(pipeline):
    """5 of 7 positive (two frames with the head hidden) is still a violation."""
    seq = [moto(1), moto(1, heads=()), moto(1), moto(1), moto(1, heads=()), moto(1), moto(1)]
    assert len(pipeline.run(seq)) == 1
    assert pipeline.results[0].details["decision"]["positive_frames"] == 5


def test_too_few_positives_in_the_window(pipeline):
    """Positives spread out so that no 0.45 s window (7 frames at 15 FPS) holds 5 of them."""
    seq = [moto(1), moto(1), moto(1, heads=()), moto(1, heads=()), moto(1), moto(1),
           moto(1, heads=()), moto(1, heads=()), moto(1), moto(1)]
    assert pipeline.run(seq) == []


def test_one_violation_per_track(pipeline):
    assert len(pipeline.run([moto(1)] * 30)) == 1


def test_counting_and_mean_thresholds_are_separate(pipeline):
    """Heads counted at 0.25 but averaging below 0.60 do not produce a violation."""
    assert pipeline.run([moto(1, heads=(("no_helmet", 0.40),))] * 10) == []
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
    confs = [0.7, 0.95, 0.8, 0.7, 0.75]
    res = pipeline.run([moto(1, heads=(("no_helmet", c),)) for c in confs])
    assert res[0].evidence_frame_idx == 1
    assert res[0].frame_idx == 4
    assert res[0].details["heads"] == [{"label": "no_helmet", "conf": 0.95,
                                        "bbox": [35, 185, 65, 215], "position": None}]


def test_rule_requires_resolved_head_count_conf():
    cfg = DecisionConfig(window_seconds=0.45, min_positive_ratio=0.7, min_frames=5,
                         no_helmet_mean_conf_min=0.6, vehicle_class_ratio=0.7)
    with pytest.raises(ValueError, match="head_count_conf"):
        HelmetRule(cfg)
