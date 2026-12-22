"""Camera capture thread (PROJE.md 5, NFR-06).

A background thread reads the RTSP stream and keeps only the latest frame, so a slow
detector never builds up a backlog. When the stream fails or stalls the thread reconnects
with a doubling delay (camera.reconnect_initial_seconds .. reconnect_max_seconds).
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from .config import CameraConfig

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Frame:
    idx: int            # increasing over the whole run, also across reconnects
    mono: float         # time.monotonic() at capture: used for decision windows and clips
    wall: datetime      # local time with offset: used for occurred_at and hourly counts
    image: Any          # BGR numpy array
    # Stream time of the frame (ms since the reader opened the stream; restarts at 0 on reconnect).
    stream_ms: float | None = None


class VideoReader(Protocol):
    def isOpened(self) -> bool: ...  # noqa: N802 (OpenCV API)
    def read(self) -> tuple[bool, Any]: ...
    def release(self) -> None: ...


def stream_position(reader: Any) -> float | None:
    get = getattr(reader, "get", None)
    if get is None:
        return None
    import cv2

    return round(float(get(cv2.CAP_PROP_POS_MSEC)), 1)


def open_rtsp(source: str, stall_seconds: float) -> VideoReader:
    """OpenCV/FFmpeg reader whose open and read calls give up after stall_seconds."""
    import cv2

    ms = int(stall_seconds * 1000)
    return cv2.VideoCapture(source, cv2.CAP_FFMPEG,
                            [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, ms, cv2.CAP_PROP_READ_TIMEOUT_MSEC, ms])


def local_now() -> datetime:
    return datetime.now().astimezone()


class LatestFrameCapture:
    def __init__(self, cfg: CameraConfig,
                 opener: Callable[[str, float], VideoReader] = open_rtsp,
                 mono: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime] = local_now) -> None:
        self.cfg = cfg
        self._opener = opener
        self._mono = mono
        self._wall = wall
        self._cond = threading.Condition()
        self._latest: Frame | None = None
        self._next_idx = 0
        self._stop = threading.Event()
        self._wake = threading.Event()  # reconnect_now(): cut the reconnect delay short
        self._thread: threading.Thread | None = None
        self.connected = False
        self.reconnects = 0
        self.failed_opens = 0

    # ------------------------------------------------------------------ thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=f"capture-{self.cfg.id}", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        self._stop.set()
        self._wake.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)

    def reconnect_now(self) -> None:
        """Try the stream again at once instead of after the current delay (the demo video was restarted)."""
        self._wake.set()

    def _sleep(self, delay: float) -> bool:
        """Wait delay seconds; True if reconnect_now() (or stop) ended the wait early."""
        woke = self._wake.wait(delay)
        self._wake.clear()
        return woke

    def _run(self) -> None:
        delay = self.cfg.reconnect_initial_seconds
        first = True
        while not self._stop.is_set():
            if not first:
                self.reconnects += 1
            first = False
            reader = self._opener(self.cfg.source, self.cfg.stall_seconds)
            if not reader.isOpened():
                self.failed_opens += 1
                reader.release()
                log.warning("camera %s: cannot open stream, retrying in %.1f s", self.cfg.id, delay)
                if self._sleep(delay):
                    delay = self.cfg.reconnect_initial_seconds
                else:
                    delay = min(delay * 2, self.cfg.reconnect_max_seconds)
                continue
            log.info("camera %s: stream opened", self.cfg.id)
            self.connected = True
            got_frame = False
            try:
                while not self._stop.is_set():
                    ok, image = reader.read()
                    if not ok or image is None:
                        break
                    got_frame = True
                    self._publish(image, stream_position(reader))
            finally:
                reader.release()
                self.connected = False
            if got_frame:
                delay = self.cfg.reconnect_initial_seconds
            if not self._stop.is_set():
                log.warning("camera %s: stream lost or stalled, reconnecting in %.1f s", self.cfg.id, delay)
                if self._sleep(delay):
                    delay = self.cfg.reconnect_initial_seconds
                elif not got_frame:
                    delay = min(delay * 2, self.cfg.reconnect_max_seconds)

    def _publish(self, image: Any, stream_ms: float | None = None) -> None:
        frame = Frame(self._next_idx, self._mono(), self._wall(), image, stream_ms)
        self._next_idx += 1
        with self._cond:
            self._latest = frame
            self._cond.notify_all()

    # ------------------------------------------------------------------ consumer
    def latest(self, after_idx: int, timeout: float) -> Frame | None:
        """Newest frame with idx > after_idx, waiting up to timeout seconds; None if none came."""
        deadline = self._mono() + timeout
        with self._cond:
            while not self._stop.is_set():
                if self._latest is not None and self._latest.idx > after_idx:
                    return self._latest
                remaining = deadline - self._mono()
                if remaining <= 0:
                    return None
                self._cond.wait(remaining)
        return None
