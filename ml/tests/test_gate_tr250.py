import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from gate_tr250 import fingerprint, gate, score, split_halves  # noqa: E402


def row(corrected, truth, conf):
    return {"corrected": corrected, "truths": [truth], "ocr": [["x", conf], ["y", 0.99]]}


def test_split_is_disjoint_complete_and_order_independent():
    ids = [f"p{i}" for i in range(245)]
    a, b = split_halves(ids, 0, 120), split_halves(ids[::-1], 0, 120)
    assert a == b and len(a["decision"]) == 120 and len(a["test"]) == 125
    assert not a["decision"] & a["test"] and a["decision"] | a["test"] == set(ids)
    assert fingerprint(a["decision"]) != fingerprint(split_halves(ids, 1, 120)["decision"])
    with pytest.raises(ValueError):
        split_halves(["a", "a", "b"], 0, 1)


def test_score_counts_confident_wrong_reads():
    s = score([row("A", "A", 0.95), row("B", "A", 0.90), row("B", "A", 0.89), row(None, "A", 0.99)], 0.90)
    assert (s["n"], s["read"], s["correct"], s["wrong"], s["wrong_conf"]) == (4, 3, 1, 2, 1)


def test_gate_needs_both_conditions():
    base = {"n": 120, "correct": 100, "wrong_conf": 8}
    assert gate(base, {"n": 120, "correct": 100, "wrong_conf": 8})["passed"]
    assert not gate(base, {"n": 120, "correct": 99, "wrong_conf": 0})["passed"]
    assert not gate(base, {"n": 120, "correct": 120, "wrong_conf": 9})["passed"]
    with pytest.raises(ValueError):
        gate(base, {"n": 119, "correct": 110, "wrong_conf": 0})
