import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from eval_ocr import apply_tr_fixes, char_accuracy, degrade, drop_small_lines, group_bootstrap, norm_text, padded_box  # noqa: E402


def test_norm_and_char_accuracy():
    assert norm_text("06 abc 123,") == "06ABC123"
    assert char_accuracy("06ABC123", "06ABC123") == 1
    assert char_accuracy("06ABX123", "06ABC123") == pytest.approx(7 / 8)
    assert char_accuracy("", "06ABC123") == 0
    assert char_accuracy("06ABC1234567890", "06ABC123") == pytest.approx(1 / 8)
    assert char_accuracy("XXXXXXXXXXXXXXXXXX", "06ABC123") == 0


def test_padded_box_is_clipped():
    assert padded_box(10, 10, 110, 30, .1, 1000, 1000) == (0, 8, 120, 32)
    assert padded_box(950, 0, 1000, 20, .1, 1000, 1000) == (945, 0, 1000, 22)


def test_degrade_keeps_size_and_skips_upscale():
    crop = (np.random.default_rng(0).random((40, 160, 3)) * 255).astype(np.uint8)
    out = degrade(crop, 40, 0.6, 75)
    assert out.shape == crop.shape and not np.array_equal(out, crop)
    assert degrade(crop, 200, 0.6, 75) is crop


def test_apply_tr_fixes():
    fixes = [{"file_stem": "06  AB 1", "action": "rename_text", "value": "06 AB 1"},
             {"file_stem": "06 X 9", "action": "exclude", "value": ""},
             {"file_stem": "06 M 1", "action": "fix_text", "value": "06 N 1"},
             {"file_stem": "06 M 1", "action": "accept_alt", "value": "06 W 1"}]
    out = apply_tr_fixes(["06  AB 1", "06 X 9", "06 M 1", "34 A 1"], fixes)
    assert [o["id"] for o in out] == ["06  AB 1", "06 M 1", "34 A 1"]
    assert out[1]["truths"] == ["06N1", "06W1"] and out[1]["original"] == "06M1"
    with pytest.raises(ValueError):
        apply_tr_fixes(["a"], [{"file_stem": "b", "action": "exclude", "value": ""}])


def test_group_bootstrap_uses_groups():
    lo, hi = group_bootstrap(["a"] * 10 + ["b"], [1] * 10 + [0], 500, 0)
    assert lo < 0.5 < hi  # only two groups: wide interval
    lo, hi = group_bootstrap([str(i) for i in range(200)], [1] * 200, 200, 0)
    assert lo == hi == 1


def test_drop_small_lines():
    from types import SimpleNamespace as B
    strip = B(text="ES-VILA VELHA", box=(0, 0, 100, 8))
    top, bottom = B(text="ABC", box=(10, 10, 90, 40)), B(text="1234", box=(10, 45, 90, 75))
    assert drop_small_lines([strip, top, bottom], 0.6) == [top, bottom]
    assert drop_small_lines([strip, top, bottom], 0) == [strip, top, bottom]
    assert drop_small_lines([], 0.6) == []


def test_preprocess_modes():
    from eval_ocr import preprocess
    crop = (np.random.default_rng(1).random((30, 100, 3)) * 255).astype(np.uint8)
    pc = {"min_width": 320, "clahe_clip": 2.0, "sharpen": 0.5}
    assert preprocess(crop, "none", pc) is crop
    assert preprocess(crop, "upscale", pc).shape == (96, 320, 3)
    out = preprocess(crop, "enhance", pc)
    assert out.shape == (96, 320, 3) and np.array_equal(out[..., 0], out[..., 1])
    big = np.zeros((100, 400, 3), np.uint8)
    assert preprocess(big, "upscale", pc).shape == big.shape


def test_warp_rotate_angle():
    from eval_ocr import rotate, text_angle, warp_quad
    img = np.zeros((100, 200, 3), np.uint8)
    out = warp_quad(img, [(10, 10), (110, 20), (110, 60), (10, 50)])
    assert out.shape[1] == 100 and 39 <= out.shape[0] <= 41
    assert text_angle([[[0, 0], [10, 10], [10, 20], [0, 10]]]) == pytest.approx(45)
    assert text_angle([]) is None
    r = rotate(img, 90)
    assert r.shape[:2] == (200, 100)


def test_group_lines_and_rects():
    from eval_ocr import band_rects, group_lines, two_line_rects
    # one line split into two side-by-side boxes with a small vertical shift stays one line
    assert group_lines([(0, 10, 40, 30), (45, 12, 90, 32)], 0.7) == [[0, 1]]
    # tilted two-line plate: overlap 0.5 of the smaller height -> two lines, top first
    boxes = [(10, 20, 90, 60), (30, 0, 100, 40)]
    assert group_lines(boxes, 0.7) == [[1], [0]]
    r = two_line_rects(boxes, group_lines(boxes, 0.7), 0.0, 120, 70)
    assert r == [(30, 0, 101, 41), (10, 20, 91, 61)]
    assert two_line_rects([(0, 0, 10, 10)], [[0]], 0.1, 20, 20) is None
    assert band_rects([[0.0, 0.5], [0.5, 1.0]], 100, 40) == [(0, 0, 100, 20), (0, 20, 100, 40)]


def test_shards_cover_rows_once():
    from eval_ocr import parse_shard, shard_rows
    rows = list(range(10))
    parts = [shard_rows(rows, (k, 3)) for k in range(3)]
    assert sorted(x for p in parts for x in p) == rows
    assert parts[1] == [1, 4, 7]
    assert shard_rows(rows, None) == rows
    assert parse_shard("2/4") == (2, 4) and parse_shard(None) is None
    with pytest.raises(ValueError):
        parse_shard("4/4")


def test_split_batch_ms_by_line_count():
    from eval_ocr import split_batch_ms
    assert split_batch_ms(90.0, [2, 1]) == [60.0, 30.0]
    assert split_batch_ms(10.0, []) == []
