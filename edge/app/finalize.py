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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .config import EdgeConfig
from .evidence.packager import ClipEncoder, EvidenceInput, encode_clip, write_package
from .measure import MeasureLog
from .ocr.consensus import READ, PlateRead, PlateResult, consensus
from .ocr.plate_formats import plate_format
from .pipeline import FinalizeJob

log = logging.getLogger(__name__)


class PlateReader(Protocol):
    def read(self, crop: np.ndarray) -> PlateRead: ...


class EventFinalizer:
    def __init__(self, cfg: EdgeConfig, reader: PlateReader, model_info: dict[str, Any],
                 work_dir: Path, outbox_dir: Path,
                 on_plate: Callable[[int, str], None] | None = None,
                 encoder: ClipEncoder = encode_clip,
                 mono: Callable[[], float] = time.monotonic,
                 measure: MeasureLog | None = None) -> None:
        self.cfg = cfg
        self.measure = measure or MeasureLog(None)
        self.reader = reader
        self.model_info = model_info
        self.work_dir = work_dir
        self.outbox_dir = outbox_dir
        self.on_plate = on_plate  # (track_id, plate text) after a READ, for the live overlay
        self.encoder = encoder
        self._mono = mono
        self._queue: queue.Queue[tuple[FinalizeJob, float] | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._compressor = ThreadPoolExecutor(1, thread_name_prefix="clip-compress")
        self._open = 0  # submitted and not finished yet
        self._lock = threading.Lock()
        self.packaged = 0
        self.failed = 0

    def plate_result(self, job: FinalizeJob, ocr_ms: list[float] | None = None) -> tuple[PlateResult, list[int]]:
        """OCR + consensus; the time per crop is appended to ocr_ms."""
        reads: list[PlateRead] = []
        for c in job.crops:
            t0 = time.perf_counter()
            reads.append(self.reader.read(c.image))
            if ocr_ms is not None:
                ocr_ms.append(round((time.perf_counter() - t0) * 1000, 1))
        o = self.cfg.ocr
        res = consensus(reads, job.plate_seen, o.consensus_conf_min, o.char_conf_min, o.min_agreeing_reads,
                        plate_format(o.plate_format))
        return res, [c.frame_idx for c in job.crops]

    def finalize(self, job: FinalizeJob, queue_ms: float = 0.0) -> Path:
        ev = job.event
        ocr_ms: list[float] = []
        plate, read_frames = self.plate_result(job, ocr_ms)
        inp = EvidenceInput(
            event_id=ev.event_id, camera_id=self.cfg.camera.id, occurred_at=ev.occurred_at, result=ev.result,
            original=ev.original, annotated=ev.annotated,
            plate_crop=job.crops[0].image if job.crops else None,
            clip_frames=job.clip_frames, plate=plate, read_frames=read_frames, model=self.model_info)
        path = write_package(inp, self.cfg.evidence, self.work_dir, self.outbox_dir,
                             self.cfg.camera.target_fps, encoder=self.encoder)
        self.packaged += 1
        self.measure.write("finalized", event_id=ev.event_id, queue_ms=round(queue_ms, 1), ocr_ms=ocr_ms,
                           plate_status=plate.status, crops=len(job.crops))
        if plate.status == READ and plate.text and self.on_plate:
            self.on_plate(ev.result.track_id, plate.text)
        log.info("event %s: plate %s (%d reads), packaged %.1f s after the decision", ev.event_id,
                 plate.status, len(read_frames), self._mono() - ev.decided_mono)
        return path

    # ------------------------------------------------------------------ worker
    def submit(self, job: FinalizeJob) -> None:
        self.measure.write("clip_done", event_id=job.event.event_id)
        with self._lock:
            waits = self._open > 0
            self._open += 1
        if waits:
            # Behind another event: raw clip frames would pile up (0.7 GB per event at 1440p). Frames
            # shared by overlapping events are compressed once.
            self._compressor.submit(self._compress, job)
        self._queue.put((job, time.perf_counter()))

    def _compress(self, job: FinalizeJob) -> None:
        for f in job.clip_frames:
            f.compress(self.cfg.evidence.jpeg_quality)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="finalizer", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        """Finish the queued jobs, then stop."""
        self._queue.put(None)
        if self._open:
            log.info("packaging %d waiting event(s) before stopping", self._open)
        if self._thread is not None:
            self._thread.join(timeout)
        self._compressor.shutdown(wait=False, cancel_futures=True)

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            job, queued = item
            try:
                self.finalize(job, (time.perf_counter() - queued) * 1000)
            except Exception:
                self.failed += 1
                log.exception("event %s could not be packaged", job.event.event_id)
            finally:
                with self._lock:
                    self._open -= 1
            del job, item  # do not hold the frames of the last event while idle
