"""Event finalizer: OCR on the kept plate crops, consensus (7.6), evidence package (8.2).

Runs in its own worker thread (PROJE.md 7.7: OCR off the detection loop) and only for
tracks that produced a violation. The plate reader is pluggable: the PaddleOCR reader in
production, a scripted one in tests.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .config import EdgeConfig
from .evidence.packager import ClipEncoder, EvidenceInput, encode_clip, write_package
from .ocr.consensus import READ, PlateRead, PlateResult, consensus
from .pipeline import FinalizeJob

log = logging.getLogger(__name__)


class PlateReader(Protocol):
    def read(self, crop: np.ndarray) -> PlateRead: ...


class EventFinalizer:
    def __init__(self, cfg: EdgeConfig, reader: PlateReader, model_info: dict[str, Any],
                 work_dir: Path, outbox_dir: Path,
                 on_plate: Callable[[int, str], None] | None = None,
                 encoder: ClipEncoder = encode_clip,
                 mono: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.reader = reader
        self.model_info = model_info
        self.work_dir = work_dir
        self.outbox_dir = outbox_dir
        self.on_plate = on_plate  # (track_id, plate text) after a READ, for the live overlay
        self.encoder = encoder
        self._mono = mono
        self._queue: queue.Queue[FinalizeJob | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self.packaged = 0
        self.failed = 0

    def plate_result(self, job: FinalizeJob) -> tuple[PlateResult, list[int]]:
        reads: list[PlateRead] = [self.reader.read(c.image) for c in job.crops]
        o = self.cfg.ocr
        res = consensus(reads, job.plate_seen, o.consensus_conf_min, o.char_conf_min, o.min_agreeing_reads)
        return res, [c.frame_idx for c in job.crops]

    def finalize(self, job: FinalizeJob) -> Path:
        ev = job.event
        plate, read_frames = self.plate_result(job)
        inp = EvidenceInput(
            event_id=ev.event_id, camera_id=self.cfg.camera.id, occurred_at=ev.occurred_at, result=ev.result,
            original=ev.original, annotated=ev.annotated,
            plate_crop=job.crops[0].image if job.crops else None,
            clip_frames=job.clip_frames, plate=plate, read_frames=read_frames, model=self.model_info)
        path = write_package(inp, self.cfg.evidence, self.work_dir, self.outbox_dir,
                             self.cfg.camera.target_fps, encoder=self.encoder)
        self.packaged += 1
        if plate.status == READ and plate.text and self.on_plate:
            self.on_plate(ev.result.track_id, plate.text)
        log.info("event %s: plate %s (%d reads), packaged %.1f s after the decision", ev.event_id,
                 plate.status, len(read_frames), self._mono() - ev.decided_mono)
        return path

    # ------------------------------------------------------------------ worker
    def submit(self, job: FinalizeJob) -> None:
        self._queue.put(job)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="finalizer", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        """Finish the queued jobs, then stop."""
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                return
            try:
                self.finalize(job)
            except Exception:
                self.failed += 1
                log.exception("event %s could not be packaged", job.event.event_id)
