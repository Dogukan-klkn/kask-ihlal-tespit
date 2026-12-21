"""Crop enhancement (7.3) and line bands (decision 72)."""
import numpy as np
import pytest

from app.config import EnhanceConfig
from app.ocr.preprocess import band_rects, cut_left, enhance, line_crops

ENH = EnhanceConfig(min_width=320, clahe_clip=2.0, clahe_tile=4, sharpen=0.5, sharpen_sigma=1.0)
TR_BANDS = [(0.0, 0.56), (0.44, 0.96)]  # edge/config ocr.line_bands


def plate(w=120, h=75, seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)


def test_narrow_crop_is_upscaled_to_min_width_keeping_aspect():
    out = enhance(plate(120, 75), ENH)
    assert out.shape == (200, 320, 3)  # 75 * 320 / 120


def test_wide_crop_keeps_its_size():
    out = enhance(plate(400, 250), ENH)
    assert out.shape == (250, 400, 3)


def test_output_is_grey_over_three_channels():
    out = enhance(plate(), ENH)
    assert out.dtype == np.uint8
    assert np.array_equal(out[..., 0], out[..., 1]) and np.array_equal(out[..., 1], out[..., 2])


def test_sharpen_zero_skips_the_unsharp_mask():
    img = plate(400, 250)
    soft = enhance(img, ENH.model_copy(update={"sharpen": 0.0}))
    sharp = enhance(img, ENH)
    assert not np.array_equal(soft, sharp)


def test_non_bgr_input_is_rejected():
    with pytest.raises(ValueError, match="BGR"):
        enhance(np.zeros((10, 10), np.uint8), ENH)
    with pytest.raises(ValueError, match="BGR"):
        enhance(np.zeros((0, 10, 3), np.uint8), ENH)


def test_band_pixel_bounds_turkish_layout():
    # 320 x 200 enhanced crop: upper 0-112 (0.56 * 200), lower 88-192 (0.44 / 0.96 * 200).
    assert band_rects(TR_BANDS, 320, 200) == [(0, 0, 320, 112), (0, 88, 320, 192)]


def test_bands_are_at_least_one_pixel_and_clipped():
    assert band_rects([(0.5, 0.5)], 10, 3) == [(0, 1, 10, 2)]
    assert band_rects([(0.9, 1.0)], 10, 1) == [(0, 0, 10, 1)]


def test_line_crops_are_full_width_and_top_to_bottom():
    img = np.zeros((200, 320, 3), np.uint8)
    img[:100] = 50
    img[100:] = 200
    upper, lower = line_crops(img, TR_BANDS)
    assert upper.shape == (112, 320, 3) and lower.shape == (104, 320, 3)
    assert upper[0, 0, 0] == 50 and lower[-1, 0, 0] == 200


def test_cut_left_removes_the_share_of_the_width():
    img = np.arange(2 * 100 * 3, dtype=np.uint8).reshape(2, 100, 3)
    assert np.array_equal(cut_left(img, 0.14), img[:, 14:])
    assert cut_left(img, 0.0) is img
