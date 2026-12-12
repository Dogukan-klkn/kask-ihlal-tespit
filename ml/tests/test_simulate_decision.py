import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))
from simulate_decision import FrameRule, SecondsRule, evaluate, first_fire  # noqa: E402

T = [i * 0.2 for i in range(10)]  # 5 FPS


def test_frame_rule_needs_full_window_k_positives_and_mean():
    r = FrameRule(window=3, k=2, mean_min=0.6)
    assert not r.fires(T[:2], [0.9, 0.9])            # window not full yet
    assert r.fires(T[:3], [0.9, None, 0.7])          # 2 of 3, mean 0.8
    assert not r.fires(T[:3], [0.9, None, None])     # 1 of 3
    assert not r.fires(T[:3], [0.5, 0.6, None])      # mean 0.55 < 0.6


def test_seconds_rule_uses_frames_inside_the_window_only():
    r = SecondsRule(seconds=0.6, ratio=0.5, min_frames=2, mean_min=0.6)  # 3 frames at 5 FPS
    confs = [0.9, 0.9, None, None, None, 0.8]
    assert first_fire(r, T[:6], confs) == pytest.approx(0.2)  # frames 0 and 1
    assert not r.fires(T[:5], confs[:5])                      # last 3 frames have no positive


def test_seconds_rule_is_frame_rate_independent():
    r = SecondsRule(seconds=1.0, ratio=0.5, min_frames=2, mean_min=0.6)
    t5 = [i / 5 for i in range(5)]
    t15 = [i / 15 for i in range(15)]
    assert r.fires(t5, [0.9, None, 0.9, None, 0.9])            # 3/5
    assert r.fires(t15, [0.9 if i % 2 == 0 else None for i in range(15)])  # 8/15
    assert not r.fires(t15, [0.9 if i % 3 == 0 else None for i in range(15)])  # 5/15 < 0.5


def test_evaluate_counts_tp_fn_and_false_alarms():
    rule = FrameRule(1, 1, 0.6)
    units = [
        {"gt": "positive", "times": T[:3], "confs": [None, 0.9, None]},
        {"gt": "positive", "times": T[:3], "confs": [None, None, None]},
        {"gt": "negative", "times": T[:3], "confs": [0.7, None, None]},
        {"gt": "no-head", "times": T[:3], "confs": [0.8, None, None]},
    ]
    r = evaluate(units, rule)
    assert (r["tp"], r["fn"], r["fp_negative"], r["fp_no_head"]) == (1, 1, 1, 1)
    assert r["recall"] == 0.5 and r["precision"] == pytest.approx(1 / 3, abs=1e-4)
    assert r["median_delay_s"] == pytest.approx(0.2)
