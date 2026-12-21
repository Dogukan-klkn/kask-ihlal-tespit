"""Plate crop preparation before recognition (PROJE.md 7.3, decision 72).

enhance(): cubic upscale of narrow crops, grey, CLAHE, unsharp mask, back to 3 channels.
line_crops(): the two full-width horizontal bands of a two-line Turkish motorcycle plate.
All parameters come from edge/config (ocr.enhance, ocr.line_bands).
"""
from __future__ import annotations

from collections.abc import Sequence

import cv2
import numpy as np

from ..config import EnhanceConfig

Rect = tuple[int, int, int, int]  # x0, y0, x1, y1 (x1, y1 exclusive)


def enhance(crop: np.ndarray, cfg: EnhanceConfig) -> np.ndarray:
    """BGR crop -> enhanced BGR crop (grey replicated over 3 channels for the OCR engine)."""
    if crop.ndim != 3 or crop.shape[2] != 3 or crop.size == 0:
        raise ValueError(f"expected a non-empty BGR image, got shape {crop.shape}")
    h, w = crop.shape[:2]
    if w < cfg.min_width:
        new_h = max(1, round(h * cfg.min_width / w))
        crop = cv2.resize(crop, (cfg.min_width, new_h), interpolation=cv2.INTER_CUBIC)
    grey = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=cfg.clahe_clip, tileGridSize=(cfg.clahe_tile, cfg.clahe_tile))
    grey = clahe.apply(grey)
    if cfg.sharpen > 0:
        blurred = cv2.GaussianBlur(grey, (0, 0), cfg.sharpen_sigma)
        grey = cv2.addWeighted(grey, 1 + cfg.sharpen, blurred, -cfg.sharpen, 0)
    return cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR)


def band_rects(bands: Sequence[tuple[float, float]], width: int, height: int) -> list[Rect]:
    """Full-width bands given as [top, bottom] shares of the height; every band is >= 1 px tall."""
    rects = []
    for top, bottom in bands:
        y0 = max(0, int(top * height))
        y1 = min(height, max(y0 + 1, int(round(bottom * height))))
        rects.append((0, y0, width, y1))
    return rects


def cut_left(crop: np.ndarray, share: float) -> np.ndarray:
    """The crop without its left `share` of the width (country strip); share 0 returns it unchanged."""
    return crop[:, int(round(share * crop.shape[1])):] if share > 0 else crop


def line_crops(crop: np.ndarray, bands: Sequence[tuple[float, float]]) -> list[np.ndarray]:
    """Upper and lower line images of a (normally enhanced) plate crop, top to bottom."""
    h, w = crop.shape[:2]
    return [crop[y0:y1, x0:x1] for x0, y0, x1, y1 in band_rects(bands, w, h)]
