"""Edge service for one camera: `python -m app.main --config config/cam01.yaml` (PROJE.md 5, 6).

Threads: capture (latest frame), main loop (detector -> pipeline -> MJPEG), finalizer (OCR +
package), uploader (outbox), heartbeat, MJPEG server. Each camera runs as its own process, and
OCR inference in a child process of it (Paddle would block the main loop).
Relative paths: model files from the repository root (models/), working folders from edge/.
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .association import Detection, VehicleGroup
from .capture import Frame, LatestFrameCapture
from .control import ControlServer, DetectionSwitch
from .config import ConfigError, EdgeConfig, load_config
from .counts import HourlyCounts
from .evidence.packager import ClipEncoder, encode_clip
from .evidence.uploader import Uploader
from .finalize import EventFinalizer, PlateReader
from .heartbeat import MAX_BUCKETS, Heartbeat
from .measure import MeasureLog
from .ocr.plate_formats import FORMATS
from .pipeline import CameraPipeline, PendingEvent
from .rules.base import RuleResult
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
                 encoder: ClipEncoder = encode_clip, mono: Callable[[], float] = time.monotonic,
                 run_info: dict[str, Any] | None = None, switch: DetectionSwitch | None = None) -> None:
        self.cfg = cfg
        # Demo control (decision 100): None = detection always on, exactly as without DEMO_MODE.
        self.switch = switch
        self._switch_generation = 0
        self.detector = detector
        self._mono = mono
        ev, rt = cfg.evidence, cfg.runtime
        # Every camera process has its own folders: a shared outbox would be uploaded with the wrong
        # camera key (HTTP 403) by whichever process saw the package first.
        cam = cfg.camera.id
        self.outbox = resolve(ev.outbox_dir, edge_root) / cam
        self.source = source or LatestFrameCapture(cfg.camera)
        self.counts = HourlyCounts(resolve(rt.state_dir, edge_root) / f"counts_{cfg.camera.id}.json", MAX_BUCKETS)
        self.measure = MeasureLog(None if rt.measure_dir is None else resolve(rt.measure_dir, edge_root)
                                  / f"{cfg.camera.id}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl")
        # The config is logged without the camera's API key.
        self.measure.write("run", camera=cfg.camera.id, model=model_info,
                           config=cfg.model_dump(mode="json", exclude={"camera": {"api_key"}}), **(run_info or {}))
        on = self.measure.enabled
        self._on = on
        # One plate-text map for every run (the finalizer keeps a reference); cleared per run.
        self.plate_texts: dict[int, str] = {}
        self.pipeline = self._new_pipeline()
        self.finalizer = EventFinalizer(cfg, reader, model_info, resolve(ev.output_dir, edge_root) / cam, self.outbox,
                                        on_plate=self.plate_texts.__setitem__, encoder=encoder,
                                        measure=self.measure)
        base = cfg.camera.backend_url.rstrip("/")
        self.uploader = Uploader(cfg.uploader, f"{base}/ingest/violations", cfg.camera.api_key, self.outbox,
                                 resolve(ev.rejected_dir, edge_root) / cam,
                                 on_sent=lambda event_id, _: self.measure.write("accepted", event_id=event_id))
        self.heartbeat = Heartbeat(f"{base}/ingest/heartbeat", cfg.camera.api_key, rt.heartbeat_seconds,
                                   cfg.uploader.timeout_seconds, self.counts, lambda: self.pipeline.meter.fps)
        self.hub = FrameHub(cfg.stream)
        self.stream = MjpegServer(cfg.stream, cfg.camera.id, self.hub) if cfg.stream.enabled else None
        self.processed = 0

    def _new_pipeline(self) -> CameraPipeline:
        p = CameraPipeline(self.cfg, [HelmetRule(self.cfg.decision)], self.counts,
                           on_event=self._log_event if self._on else None,
                           on_repeat=self._log_repeat if self._on else None)
        p.plate_texts = self.plate_texts
        return p

    def apply_switch(self) -> bool:
        """Main loop thread: act on a detection switch change; True if frames are to be detected.

        Every change hands the pending events of the run that ends to the finalizer (they were
        decided during that run) and starts the next run with an empty pipeline and tracker.
        """
        if self.switch is None:
            return True
        generation, enabled = self.switch.state()
        if generation != self._switch_generation:
            self._switch_generation = generation
            for job in self.pipeline.flush():
                self.finalizer.submit(job)
            self.plate_texts.clear()
            self.pipeline = self._new_pipeline()
            reset = getattr(self.detector, "reset", None)
            if reset is not None:
                reset()
            self.measure.write("detection", enabled=enabled, generation=generation)
        return enabled

    def step(self, frame: Frame) -> None:
        if not self.apply_switch():
            self.hub.offer(lambda: frame.image)  # live view without boxes; nothing is decided
            self.processed += 1
            return
        t0 = time.perf_counter()
        detections = self.detector.track(frame.image)
        t1 = time.perf_counter()
        jobs = self.pipeline.process(frame, detections)
        t2 = time.perf_counter()
        for job in jobs:
            self.finalizer.submit(job)
        self.measure.write("frame", idx=frame.idx, captured_wall=round(frame.wall.timestamp(), 4),
                           stream_ms=frame.stream_ms,
                           track_ms=round((t1 - t0) * 1000, 1), process_ms=round((t2 - t1) * 1000, 1),
                           detections=len(detections))
        self.hub.offer(lambda: self.pipeline.overlay(frame.image))
        self.processed += 1

    def _log_event(self, ev: PendingEvent, frame: Frame, group: VehicleGroup) -> None:
        r = ev.result
        self.measure.write("event", event_id=ev.event_id, frame_idx=frame.idx,
                           captured_wall=round(frame.wall.timestamp(), 4), stream_ms=frame.stream_ms,
                           evidence_frame_idx=r.evidence_frame_idx,
                           track_id=r.track_id, vehicle_box=[round(v, 1) for v in group.vehicle.box],
                           rider_count=r.details["rider_count"], violator_count=r.details["violator_count"])

    def _log_repeat(self, r: RuleResult, frame: Frame, group: VehicleGroup, earlier: int) -> None:
        self.measure.write("repeat", frame_idx=frame.idx, captured_wall=round(frame.wall.timestamp(), 4),
                           stream_ms=frame.stream_ms, track_id=r.track_id, repeat_of=earlier,
                           vehicle_box=[round(v, 1) for v in group.vehicle.box])

    def start(self) -> None:
        self.finalizer.start()
        self.uploader.start()
        self.heartbeat.start()
        if self.stream is not None:
            self.stream.start()
        if self.switch is not None:
            reconnect = getattr(self.source, "reconnect_now", None)
            if reconnect is not None:
                self.switch.on_change(lambda enabled: reconnect() if enabled else None)
        self.source.start()

    def warm_up(self) -> None:
        """Demo control only: one inference on a blank frame, so the first demo run does not lose
        its first seconds to a cold model (GPU kernels load on the first call). Tracks are reset."""
        if self.switch is None:
            return
        t0 = time.perf_counter()
        self.detector.track(np.zeros((720, 1280, 3), np.uint8))
        reset = getattr(self.detector, "reset", None)
        if reset is not None:
            reset()
        log.info("detector warmed up in %.1f s", time.perf_counter() - t0)

    def run(self, stop: threading.Event) -> None:
        """Process the newest frame at most target_fps times per second until stop is set."""
        try:
            self.warm_up()
        except Exception:
            log.exception("warm-up failed")
        period = 1.0 / self.cfg.camera.target_fps
        last_idx, next_due = -1, 0.0
        while not stop.is_set():
            wait = next_due - self._mono()
            if wait > 0 and stop.wait(wait):
                break
            frame = self.source.latest(last_idx, self.cfg.camera.stall_seconds)
            if frame is None:
                self.apply_switch()  # the demo video is stopped: still close the run promptly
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
        self.finalizer.stop()  # no timeout: giving up here would lose decided violations
        self.uploader.stop(timeout)
        self.uploader.run_once()
        self.heartbeat.stop(timeout)
        if self.stream is not None:
            self.stream.stop()
        self.measure.close()


def git_commit() -> str | None:  # pragma: no cover - environment dependent
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def build(cfg: EdgeConfig, run_info: dict[str, Any] | None = None,
          switch: DetectionSwitch | None = None) -> CameraService:  # pragma: no cover - needs the model and PaddleOCR
    from .detector import YoloDetector
    from .ocr.worker import ProcessPlateReader

    detector = YoloDetector(cfg.model, resolve(cfg.model.detector, REPO_ROOT))
    reader = ProcessPlateReader(cfg.ocr, resolve(cfg.ocr.model_cache_dir, EDGE_ROOT))
    return CameraService(cfg, detector, reader, {"detector": Path(cfg.model.detector).stem, "ocr": cfg.ocr.rec_model},
                         run_info=run_info, switch=switch)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - process entry point
    ap = argparse.ArgumentParser(description="Helmet violation edge service (one camera)")
    ap.add_argument("--config", required=True, help="camera config, e.g. config/cam01.yaml")
    ap.add_argument("--log-level", default="INFO")
    ap.add_argument("--measure-dir", help="write the F9 measurement log here (overrides runtime.measure_dir)")
    ap.add_argument("--plate-format", choices=sorted(FORMATS), help="plate rules (overrides ocr.plate_format)")
    ap.add_argument("--run-note", default="", help="stored in the measurement log, e.g. the video behind the stream")
    ap.add_argument("--control-port", type=int,
                    help="demo control on 127.0.0.1:PORT (DEMO_MODE, decision 100); secret: EDGE_CONTROL_SECRET")
    ap.add_argument("--detection-off", action="store_true", help="with --control-port: start with detection off")
    args = ap.parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = load_config(resolve(args.config, Path.cwd()), env=read_env_file(EDGE_ROOT / ".env"))
    except ConfigError as e:
        log.error("%s", e)
        return 2
    if args.measure_dir:
        cfg = cfg.model_copy(update={"runtime": cfg.runtime.model_copy(update={"measure_dir": args.measure_dir})})
    if args.plate_format:
        cfg = cfg.model_copy(update={"ocr": cfg.ocr.model_copy(update={"plate_format": args.plate_format})})
    env = read_env_file(EDGE_ROOT / ".env")
    switch = control = None
    if args.control_port:
        switch = DetectionSwitch(enabled=not args.detection_off)
        try:
            control = ControlServer(switch, args.control_port, env.get("EDGE_CONTROL_SECRET", ""))
        except ValueError as e:
            log.error("%s", e)
            return 2
    service = build(cfg, {"config_file": args.config, "commit": git_commit(), "note": args.run_note}, switch)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    service.start()
    if control is not None:
        control.start()
    log.info("camera %s running (model %s, imgsz %d, %s plates)", cfg.camera.id, cfg.model.detector, cfg.model.imgsz,
             cfg.ocr.plate_format)
    try:
        service.run(stop)
    finally:
        if control is not None:
            control.stop()
        service.shutdown()
        service.finalizer.reader.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
