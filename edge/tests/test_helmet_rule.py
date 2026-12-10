"""Decision rule details (6.5): K of W, the two thresholds, class vote, frame drops, once per track."""
import pytest

from app.config import DecisionConfig
from app.rules.helmet_rule import HelmetRule
from tests.conftest import moto


def test_k_of_w_needed(pipeline):
    # 4 positive frames are not enough (K = 5); the 5th triggers.
    assert pipeline.run([moto(1)] * 4) == []
    res = pipeline.step(moto(1))
    assert len(res) == 1 and res[0].violation_type == "HELMET" and res[0].track_id == 1
    assert res[0].details["decision"] == {"window": 5, "positive_frames": 5, "mean_conf": 0.9}


def test_frame_drops_are_tolerated(pipeline):
    """Frames where the vehicle is missed or hidden do not reset the window."""
    frames = []
    for i in range(5):
        frames.append(moto(1))
        frames.append([])  # vehicle not detected in this frame
    assert len(pipeline.run(frames)) == 1


def test_negative_frames_inside_window(pipeline):
    """5 of 7 positive (two frames with the head hidden) is still a violation."""
    seq = [moto(1), moto(1, heads=()), moto(1), moto(1), moto(1, heads=()), moto(1), moto(1)]
    assert len(pipeline.run(seq)) == 1
    assert pipeline.results[0].details["decision"]["positive_frames"] == 5


def test_too_few_positives_in_last_w_frames(pipeline):
    """Positives spread out so that no 7-frame window holds 5 of them."""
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
    cfg = DecisionConfig(window_frames=7, min_positive_frames=5, no_helmet_mean_conf_min=0.6,
                         vehicle_class_ratio=0.7)
    with pytest.raises(ValueError, match="head_count_conf"):
        HelmetRule(cfg)
