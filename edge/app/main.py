"""Edge service for one camera: `python -m app.main --config config/cam01.yaml` (PROJE.md 5, 6).

Threads: capture (latest frame), main loop (detector -> pipeline -> MJPEG), finalizer (OCR +
package), uploader (outbox), heartbeat, MJPEG server. Each camera runs as its own process.
Relative paths: model files from the repository root (models/), working folders from edge/.
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .association import Detection
from .capture import Frame, LatestFrameCapture
from .config import ConfigError, EdgeConfig, load_config
from .counts import HourlyCounts
from .evidence.packager import ClipEncoder, encode_clip
from .evidence.uploader import Uploader
from .finalize import EventFinalizer, PlateReader
from .heartbeat import MAX_BUCKETS, Heartbeat
from .pipeline import CameraPipeline
from .rules.helmet_rule import HelmetRule
from .stream import FrameHub, MjpegServer

log = logging.getLogger("edge")

EDGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EDGE_ROOT.parent


class Detector(Protocol):
    def track(self, image: np.ndarray) -> list[Detection]: ...


class FrameSource(Protocol):
    def start(self) -> None: ...
    def stop(self, timeout: float | None = None) -> None: ...
    def latest(self, after_idx: int, timeout: float) -> Frame | None: ...


def resolve(path: str, base: Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else base / p


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines of edge/.env (comments and blank lines skipped); process env wins."""
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
    return {**values, **os.environ}


class CameraService:
    def __init__(self, cfg: EdgeConfig, detector: Detector, reader: PlateReader, model_info: dict[str, Any],
                 edge_root: Path = EDGE_ROOT, source: FrameSource | None = None,
                 encoder: ClipEncoder = encode_clip, mono: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.detector = detector
        self._mono = mono
        ev, rt = cfg.evidence, cfg.runtime
        self.outbox = resolve(ev.outbox_dir, edge_root)
        self.source = source or LatestFrameCapture(cfg.camera)
        self.counts = HourlyCounts(resolve(rt.state_dir, edge_root) / f"counts_{cfg.camera.id}.json", MAX_BUCKETS)
        self.pipeline = CameraPipeline(cfg, [HelmetRule(cfg.decision)], self.counts)
        self.finalizer = EventFinalizer(cfg, reader, model_info, resolve(ev.output_dir, edge_root), self.outbox,
                                        on_plate=self.pipeline.plate_texts.__setitem__, encoder=encoder)
        base = cfg.camera.backend_url.rstrip("/")
        self.uploader = Uploader(cfg.uploader, f"{base}/ingest/violations", cfg.camera.api_key, self.outbox,
                                 resolve(ev.rejected_dir, edge_root))
        self.heartbeat = Heartbeat(f"{base}/ingest/heartbeat", cfg.camera.api_key, rt.heartbeat_seconds,
                                   cfg.uploader.timeout_seconds, self.counts, lambda: self.pipeline.meter.fps)
        self.hub = FrameHub(cfg.stream)
        self.stream = MjpegServer(cfg.stream, cfg.camera.id, self.hub) if cfg.stream.enabled else None
        self.processed = 0

    def step(self, frame: Frame) -> None:
        detections = self.detector.track(frame.image)
        for job in self.pipeline.process(frame, detections):
            self.finalizer.submit(job)
        self.hub.offer(lambda: self.pipeline.overlay(frame.image))
        self.processed += 1

    def start(self) -> None:
        self.finalizer.start()
        self.uploader.start()
        self.heartbeat.start()
        if self.stream is not None:
            self.stream.start()
        self.source.start()

    def run(self, stop: threading.Event) -> None:
        """Process the newest frame at most target_fps times per second until stop is set."""
        period = 1.0 / self.cfg.camera.target_fps
        last_idx, next_due = -1, 0.0
        while not stop.is_set():
            wait = next_due - self._mono()
            if wait > 0 and stop.wait(wait):
                break
            frame = self.source.latest(last_idx, self.cfg.camera.stall_seconds)
            if frame is None:
                continue
            last_idx = frame.idx
            next_due = self._mono() + period
            try:
                self.step(frame)
            except Exception:
                log.exception("frame %d could not be processed", frame.idx)

    def shutdown(self, timeout: float = 30.0) -> None:
        """Stop capture, package every pending event, try one last upload, stop the rest."""
        self.source.stop(timeout)
        for job in self.pipeline.flush():
            self.finalizer.submit(job)
        self.finalizer.stop(timeout)
        self.uploader.stop(timeout)
        self.uploader.run_once()
        self.heartbeat.stop(timeout)
        if self.stream is not None:
            self.stream.stop()


def build(cfg: EdgeConfig) -> CameraService:  # pragma: no cover - needs the model and PaddleOCR
    from .detector import YoloDetector
    from .ocr.worker import PaddlePlateReader

    detector = YoloDetector(cfg.model, resolve(cfg.model.detector, REPO_ROOT))
    reader = PaddlePlateReader(cfg.ocr, resolve(cfg.ocr.model_cache_dir, EDGE_ROOT))
    return CameraService(cfg, detector, reader, {"detector": Path(cfg.model.detector).stem, "ocr": cfg.ocr.rec_model})


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - process entry point
    ap = argparse.ArgumentParser(description="Helmet violation edge service (one camera)")
    ap.add_argument("--config", required=True, help="camera config, e.g. config/cam01.yaml")
    ap.add_argument("--log-level", default="INFO")
    args = ap.parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = load_config(resolve(args.config, Path.cwd()), env=read_env_file(EDGE_ROOT / ".env"))
    except ConfigError as e:
        log.error("%s", e)
        return 2
    service = build(cfg)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    service.start()
    log.info("camera %s running (model %s, imgsz %d)", cfg.camera.id, cfg.model.detector, cfg.model.imgsz)
    try:
        service.run(stop)
    finally:
        service.shutdown()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
