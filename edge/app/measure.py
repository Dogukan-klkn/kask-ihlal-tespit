"""Measurement log for the performance and latency runs (PLAN F9; off by default).

One JSON Lines file per camera and run, switched on by runtime.measure_dir. Every record has
`type`, `wall` (epoch seconds, comparable between processes on one machine) and:
  run       configuration, commit, video source and a free note
  frame     idx, captured_wall, track_ms, process_ms, detections (wall = processing finished)
  event     one decided violation: frame, track, vehicle box, counts (wall = decision)
  clip_done post-event clip collected, handed to the finalizer
  finalized queue_ms, ocr_ms per crop, plate_status (wall = package in the outbox)
  accepted  the backend answered 200/201
No images and no plate text are written (NFR-03).
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any


class MeasureLog:
    def __init__(self, path: Path | None, wall: Callable[[], float] = time.time) -> None:
        self._wall = wall
        self._lock = threading.Lock()
        self._file = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = path.open("a", encoding="utf-8", buffering=1)

    @property
    def enabled(self) -> bool:
        return self._file is not None

    def write(self, kind: str, **fields: Any) -> None:
        if self._file is None:
            return
        line = json.dumps({"type": kind, "wall": round(self._wall(), 4), **fields}, ensure_ascii=False)
        with self._lock:
            if self._file is not None:
                self._file.write(line + "\n")

    def close(self) -> None:
        with self._lock:
            if self._file is not None:
                self._file.close()
                self._file = None
