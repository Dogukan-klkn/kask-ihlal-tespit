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


def test_one_line_layout_matches_the_drawings():
    from common import load_config
    from synth_tr_plates import CAR_BORDER, CAR_W, one_line_boxes
    gaps = load_config("ml/configs/ocr.yaml")["synth"]["one_line"]["gaps"]
    for fmt in gaps:
        boxes = one_line_boxes(fmt, gaps)
        assert "".join(b[0] for b in boxes) == "DD" + "L" * int(fmt[0]) + "D" * int(fmt[2])
        assert CAR_W - boxes[-1][3] == 12 + CAR_BORDER  # right margin on every drawing


def test_text_region_label_and_box():
    from synth_tr_plates import one_line_boxes, text_region
    boxes = one_line_boxes("3L3D", {"3L3D": [58, 50]})
    oc = {"part_prob": 0.5, "margin_left_mm": [2, 50], "margin_mm": [2, 16]}
    seen = set()
    for seed in range(60):
        label, (x0, y0, x1, y1) = text_region("34ABC123", "3L3D", boxes, oc, random.Random(seed))
        seen.add(label)
        inside = "".join(c for c, b in zip("34ABC123", boxes) if b[1] >= x0 and b[3] <= x1)
        assert inside == label and 0 <= y0 < y1 <= 110
    assert seen == {"34ABC123", "34", "ABC123", "34ABC", "123"}
