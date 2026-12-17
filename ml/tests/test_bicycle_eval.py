import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from bicycle_eval import bicycle_outcomes  # noqa: E402

GT = np.array([[0, 0, 10, 10], [20, 20, 30, 30], [50, 50, 60, 60]], float)


def test_outcomes_prefer_bicycle_then_motorcycle():
    pred = np.array([[0, 0, 10, 10], [0, 0, 10, 9], [20, 20, 30, 30], [80, 80, 90, 90]], float)
    cls = np.array([0, 1, 0, 1])  # motorcycle, bicycle, motorcycle, motorcycle
    assert bicycle_outcomes(GT, pred, cls, 1, 0, .5) == ["bicycle", "motorcycle_only", "missed"]


def test_no_predictions_or_no_gt():
    assert bicycle_outcomes(GT, np.zeros((0, 4)), np.zeros(0, int), 1, 0, .5) == ["missed"] * 3
    assert bicycle_outcomes(np.zeros((0, 4)), GT, np.array([1, 1, 1]), 1, 0, .5) == []
