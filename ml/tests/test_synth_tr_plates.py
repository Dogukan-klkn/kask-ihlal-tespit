import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from synth_tr_plates import LINE_Y, PLATE_W, char_boxes, check_layout, random_text  # noqa: E402

LAYOUT = {"1L4D": {"top_left": 43, "top_gap": 45, "bottom_left": 56},
          "1L5D": {"top_left": 43, "top_gap": 45, "bottom_left": 48},
          "2L3D": {"top_left": 24, "top_gap": 40, "bottom_left": 65},
          "2L4D": {"top_left": 19, "top_gap": 50, "bottom_left": 54},
          "3L2D": {"top_left": 10, "top_gap": 25, "bottom_left": 83},
          "3L3D": {"top_left": 10, "top_gap": 25, "bottom_left": 65}}


def test_official_layouts_fill_the_plate_exactly():
    check_layout(LAYOUT)
    for fmt in LAYOUT:
        boxes = char_boxes(fmt, LAYOUT)
        nl, nd = int(fmt[0]), int(fmt[2])
        assert len(boxes) == 2 + nl + nd
        top = [b for b in boxes if b[2] == LINE_Y[0][0]]
        assert [b[0] for b in top] == ["D", "D"] + ["L"] * nl
        assert max(b[3] for b in boxes) <= PLATE_W - 5
        # drawings: right margin of the top line equals its left margin except 2L4D (19/19), 1L (43/43)
        assert PLATE_W - 5 - max(b[3] for b in top) == pytest.approx(LAYOUT[fmt]["top_left"])


def test_bad_layout_rejected():
    with pytest.raises(ValueError):
        check_layout({"3L3D": {"top_left": 50, "top_gap": 25, "bottom_left": 65}})


def test_random_text_is_valid_turkish_plate():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "edge"))
    from app.ocr.plate_format import is_valid
    rng = random.Random(0)
    for fmt in LAYOUT:
        for _ in range(50):
            l1, l2, text = random_text(rng, fmt, "ABCDEFGHIJKLMNOPRSTUVYZ", list(range(1, 82)))
            assert is_valid(text) and text == l1 + l2
            assert len(l1) == 2 + int(fmt[0]) and len(l2) == int(fmt[2]) and l2[0] != "0"
            assert not set(text) & set("QWX")


def test_motion_kernel_is_normalised():
    from synth_tr_plates import motion_kernel
    k = motion_kernel(7, 20.0)
    assert k.shape == (7, 7) and abs(float(k.sum()) - 1.0) < 1e-5
