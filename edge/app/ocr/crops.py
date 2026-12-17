"""Plate crop selection per track (PROJE.md 7.2).

Every frame in which a track has a plate box contributes a crop; the best N (ocr.best_n_crops)
are kept in memory for OCR. Ranking (no tuned constants): plate width in pixels x detection
confidence x log(1 + Laplacian variance). Width dominates OCR success (F8 width sweep), the
log keeps sharpness from swamping the other two.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from ..association import Box


@dataclass(order=True)
class PlateCrop:
    score: float
    frame_idx: int
    image: np.ndarray = field(compare=False)
    width: int = field(compare=False)
    conf: float = field(compare=False)
    sharpness: float = field(compare=False)


def cut(image: np.ndarray, box: Box) -> np.ndarray | None:
    """Box clipped to the image; None when less than 2 px remain on a side."""
    h, w = image.shape[:2]
    x1, y1 = max(0, int(math.floor(box[0]))), max(0, int(math.floor(box[1])))
    x2, y2 = min(w, int(math.ceil(box[2]))), min(h, int(math.ceil(box[3])))
    if x2 - x1 < 2 or y2 - y1 < 2:
        return None
    return image[y1:y2, x1:x2].copy()


def sharpness(crop: np.ndarray) -> float:
    grey = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return float(cv2.Laplacian(grey, cv2.CV_64F).var())


def crop_score(width: int, conf: float, sharp: float) -> float:
    return width * conf * math.log1p(max(0.0, sharp))


class CropKeeper:
    """Best `max_crops` crops of one track (min-heap on score)."""

    def __init__(self, max_crops: int) -> None:
        self.max_crops = max_crops
        self._heap: list[PlateCrop] = []
        self.seen = 0

    def add(self, frame_idx: int, image: np.ndarray, box: Box, conf: float) -> PlateCrop | None:
        crop = cut(image, box)
        if crop is None:
            return None
        self.seen += 1
        sharp = sharpness(crop)
        pc = PlateCrop(crop_score(crop.shape[1], conf, sharp), frame_idx, crop, crop.shape[1], conf, sharp)
        if len(self._heap) < self.max_crops:
            heapq.heappush(self._heap, pc)
        elif pc > self._heap[0]:
            heapq.heapreplace(self._heap, pc)
        return pc

    def best(self) -> list[PlateCrop]:
        """Kept crops, best first."""
        return sorted(self._heap, reverse=True)
