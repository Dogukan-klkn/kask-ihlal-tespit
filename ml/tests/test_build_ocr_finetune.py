import random
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_ocr_finetune import cap_height, label_line, rodosol_line_labels, sample_widths  # noqa: E402


def test_rodosol_line_labels():
    assert rodosol_line_labels("MRH7545", "motorcycle") == ["MRH", "7545"]
    assert rodosol_line_labels("LSL1H40", "motorcycle") == ["LSL", "1H40"]
    assert rodosol_line_labels("PJM6113", "car") == ["PJM6113"]
    with pytest.raises(ValueError):
        rodosol_line_labels("AB12", "motorcycle")


def test_sample_widths_never_enlarge():
    rng = random.Random(0)
    ws = sample_widths(120, 3, 55, 200, rng)
    assert ws[0] is None and len(ws) == 3 and all(55 <= w <= 119 for w in ws[1:])
    assert sample_widths(50, 3, 55, 200, rng) == [None]


def test_cap_height_and_label():
    img = np.zeros((100, 300, 3), np.uint8)
    assert cap_height(img, 64).shape[:2] == (64, 192)
    assert cap_height(img, 128).shape[:2] == (100, 300)
    assert label_line("train/a.jpg", "34AB") == "train/a.jpg\t34AB"
    with pytest.raises(ValueError):
        label_line("x.jpg", "A\tB")
