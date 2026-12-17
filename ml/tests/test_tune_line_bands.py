import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from tune_line_bands import candidate_bands  # noqa: E402


def test_candidate_bands_valid_and_ordered():
    bands = candidate_bands({"top": [0.0, 0.6], "mid": [0.5], "overlap": [0.05], "bottom_end": [1.0]})
    assert bands == [[[0.0, 0.55], [0.45, 1.0]]]  # top 0.6 would start below the cut: dropped
