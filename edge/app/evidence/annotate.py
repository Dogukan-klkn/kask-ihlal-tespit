"""Drawing of detections on a frame: annotated.jpg (8.2) and the MJPEG overlay (6.8).

Every counted head is marked separately, e.g. "NO HELMET 94%"; the plate box carries the
plate text when one is known ("34 ABC 12").
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import cv2
import numpy as np

from ..association import Detection
from ..ocr.plate_format_in import IN, PLATE_RE_IN

# BGR colours per class; unknown classes are drawn in grey.
COLOURS = {
    "no_helmet": (0, 0, 230),
    "helmet": (0, 170, 0),
    "motorcycle": (0, 200, 255),
    "bicycle": (255, 160, 0),
    "rider": (200, 200, 200),
    "plate": (255, 80, 80),
}
LABELS = {"no_helmet": "NO HELMET", "helmet": "HELMET", "motorcycle": "MOTORCYCLE",
          "bicycle": "BICYCLE", "rider": "RIDER", "plate": "PLATE"}


@dataclass(frozen=True)
class Overlay:
    det: Detection
    text: str | None = None  # replaces the default "<LABEL> <conf>%" (e.g. the plate text)


def label_of(det: Detection) -> str:
    base = LABELS.get(det.cls, det.cls.upper())
    if det.cls == "no_helmet":
        base = "Rider - NO HELMET"
    return f"{base} {round(det.conf * 100)}%"


def draw(image: np.ndarray, overlays: Iterable[Overlay]) -> np.ndarray:
    """Copy of the image with boxes and labels; the input is never modified."""
    out = image.copy()
    h, w = out.shape[:2]
    thickness = max(1, round(min(h, w) / 400))
    scale = max(0.4, min(h, w) / 1400)
    for ov in overlays:
        d = ov.det
        colour = COLOURS.get(d.cls, (128, 128, 128))
        x1, y1, x2, y2 = (int(round(v)) for v in d.box)
        cv2.rectangle(out, (x1, y1), (x2, y2), colour, thickness)
        text = ov.text if ov.text is not None else label_of(d)
        (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
        ty = y1 - 4 if y1 - th - base - 4 >= 0 else y2 + th + 4
        cv2.rectangle(out, (x1, ty - th - base), (x1 + tw + 4, ty + base), colour, -1)
        cv2.putText(out, text, (x1 + 2, ty), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255),
                    thickness, cv2.LINE_AA)
    return out


def format_plate(text: str) -> str:
    """'34ABC12' -> '34 ABC 12', 'TS17C3932' -> 'TS 17 C 3932' (display only, as in the frontend)."""
    if IN.is_valid(text):
        return " ".join(PLATE_RE_IN.fullmatch(text).groups())
    if len(text) < 3 or not text[:2].isdigit():
        return text
    i = 2
    while i < len(text) and text[i].isalpha():
        i += 1
    return f"{text[:2]} {text[2:i]} {text[i:]}".strip()
