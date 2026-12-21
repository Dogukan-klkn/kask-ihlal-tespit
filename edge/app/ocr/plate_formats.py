"""Plate formats by the code used in `ocr.plate_format` and in the backend's camera record."""
from __future__ import annotations

from .plate_format import TR, PlateFormat
from .plate_format_in import IN

FORMATS: dict[str, PlateFormat] = {f.code: f for f in (TR, IN)}


def plate_format(code: str) -> PlateFormat:
    return FORMATS[code]
