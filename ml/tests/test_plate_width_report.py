import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from plate_width_report import exact_by_width, link_plates_to_motorcycles, min_reliable_width, recall_in_bins  # noqa: E402


def test_exact_by_width_and_alternatives():
    reads = [{"width": "orig", "group": "a", "truths": ["06N1", "06M1"], "corrected": "06M1"},
             {"width": "orig", "group": "b", "truths": ["34A1"], "corrected": None},
             {"width": 40, "group": "a", "truths": ["06N1"], "corrected": "06N1"}]
    out = exact_by_width(reads, "corrected", 100, 0)
    assert out["orig"]["n"] == 2 and out["orig"]["exact"] == 0.5
    assert out["40"]["exact"] == 1


def test_recall_in_bins_open_last():
    w = np.array([10, 35, 45, 200.0])
    hit = np.array([False, True, True, False])
    b = recall_in_bins(w, hit, [0, 30, 40])
    assert [x["n"] for x in b] == [1, 1, 2] and b[2]["to"] is None and b[2]["recall"] == 0.5


def test_link_plates_smallest_motorcycle():
    objs = [{"c": "motorcycle", "t": 1, "b": [0, 0, 100, 100]}, {"c": "motorcycle", "t": 2, "b": [40, 40, 60, 60]},
            {"c": "plate", "t": 9, "b": [45, 50, 55, 52]}, {"c": "plate", "t": 8, "b": [200, 200, 210, 205]}]
    assert link_plates_to_motorcycles(objs) == [(2, 10)]


def test_min_reliable_width_requires_monotone_tail():
    w = [30, 40, 55, 70, 90]
    assert min_reliable_width(w, [0.2, 0.85, 0.7, 0.9, 0.95], 0.8) == 70
    assert min_reliable_width(w, [0.2, 0.5, 0.6, 0.7, None], 0.8) is None
    assert min_reliable_width(w, [0.9] * 5, 0.8) == 30
