import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from simulate_plate_consensus import PENDING, OcrBox, PlateRead, agreement, br_read, decide, outcome  # noqa: E402


def pr(text, conf=0.99):
    return PlateRead(text, tuple((c, conf) for c in text))


def test_agreement_rule_sends_single_support_to_pending():
    one = [pr("34AB1234")]
    assert decide(one, 60, {"conf_min": 0.7, "char_min": 0.5})[0] == "READ"
    assert decide(one, 60, {"conf_min": 0.7, "char_min": 0.5, "agree": 2}) == (PENDING, None)
    # rule only below the width limit
    assert decide(one, 120, {"conf_min": 0.7, "char_min": 0.5, "agree": 2, "agree_below_px": 90})[0] == "READ"
    two = [pr("34AB1234"), pr("34AB1234"), pr("34AB1284")]
    assert agreement(two, "34AB1234") == 2
    assert decide(two, 60, {"conf_min": 0.5, "char_min": 0.5, "agree": 2}) == ("READ", "34AB1234")


def test_thresholds_and_outcome():
    low = [pr("34AB1234", 0.6)]
    assert decide(low, 60, {"conf_min": 0.7, "char_min": 0.9})[0] == "UNREADABLE"
    assert outcome("READ", "34AB1234", "34AB1234") == "correct"
    assert outcome("READ", "34AB1284", "34AB1234") == "wrong"
    assert outcome(PENDING, None, "34AB1234") == "manual"


def test_br_read_corrects_and_validates():
    r = br_read([OcrBox("MR1", 0.9, (0, 0, 1, 1)), OcrBox("754S", 0.9, (0, 1, 1, 2))], "Brazilian")
    assert r.text == "MRI7545"
    assert br_read([OcrBox("MR", 0.9, (0, 0, 1, 1))], "Brazilian").chars is None


def test_plate_intervals_resample_plates():
    from simulate_plate_consensus import plate_intervals
    assert plate_intervals([["correct", "correct"]] * 5, 50, 0) == {"correct": [1.0, 1.0], "wrong": [0.0, 0.0], "manual": [0.0, 0.0]}
    ci = plate_intervals([["correct"], ["wrong"]] * 10, 200, 0)
    assert ci["wrong"][0] < 0.5 < ci["wrong"][1]
