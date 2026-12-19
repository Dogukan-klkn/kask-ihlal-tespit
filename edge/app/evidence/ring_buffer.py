"""In-memory frame buffer and event clip collection (PROJE.md 8.1, FR-15).

Frames only ever live in RAM here; nothing is written to disk unless a violation turns the
collected frames into an evidence package (packager, F6).
"""
from __future__ import annotations

import threading
from collections import deque
from typing import Any

import cv2
import numpy as np


class BufferedFrame:
    """One frame in RAM. compress() swaps the raw pixels (11 MB at 1440p) for a JPEG kept in RAM."""

    __slots__ = ("frame_idx", "timestamp", "_raw", "_jpeg")

    def __init__(self, frame_idx: int, timestamp: float, image: Any) -> None:
        self.frame_idx = frame_idx
        self.timestamp = timestamp
        self._raw = image  # numpy array in production; opaque here
        self._jpeg: np.ndarray | None = None

    @property
    def compressed(self) -> bool:
        return self._jpeg is not None

    @property
    def image(self) -> Any:
        """Pixels; decoded again on every access once the frame is compressed."""
        raw = self._raw  # read once: compress() may run in another thread
        return cv2.imdecode(self._jpeg, cv2.IMREAD_COLOR) if raw is None and self._jpeg is not None else raw

    def compress(self, quality: int) -> None:
        raw = self._raw
        if self._jpeg is not None or not isinstance(raw, np.ndarray):
            return
        ok, buf = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if ok:
            self._jpeg = buf  # before dropping the pixels, so that readers always find one of them
            self._raw = None


def frames_for(seconds: float, fps: float) -> int:
    return max(1, round(seconds * fps)) if seconds > 0 else 0


class FrameRingBuffer:
    """Last `buffer_seconds` of frames. Thread-safe: the capture thread appends, others read."""

    def __init__(self, fps: float, buffer_seconds: float) -> None:
        if fps <= 0 or buffer_seconds <= 0:
            raise ValueError("fps and buffer_seconds must be positive")
        self._frames: deque[BufferedFrame] = deque(maxlen=frames_for(buffer_seconds, fps))
        self._lock = threading.Lock()

    @property
    def capacity(self) -> int:
        return self._frames.maxlen or 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._frames)

    def append(self, frame_idx: int, timestamp: float, image: Any) -> BufferedFrame:
        frame = BufferedFrame(frame_idx, timestamp, image)
        with self._lock:
            self._frames.append(frame)
        return frame

    def snapshot(self) -> list[BufferedFrame]:
        with self._lock:
            return list(self._frames)

    def get(self, frame_idx: int) -> BufferedFrame | None:
        with self._lock:
            for f in reversed(self._frames):
                if f.frame_idx == frame_idx:
                    return f
        return None

    def clear(self) -> None:
        with self._lock:
            self._frames.clear()


class EventClip:
    """Pre-event frames from the ring buffer plus `post_event_seconds` of following frames."""

    def __init__(self, pre_frames: list[BufferedFrame], fps: float, post_event_seconds: float) -> None:
        self._frames = list(pre_frames)
        self._last_idx = self._frames[-1].frame_idx if self._frames else None
        self._post_needed = frames_for(post_event_seconds, fps)
        self._post_got = 0

    @property
    def complete(self) -> bool:
        return self._post_got >= self._post_needed

    @property
    def frames(self) -> list[BufferedFrame]:
        return list(self._frames)

    def add(self, frame: BufferedFrame) -> bool:
        """Add a post-event frame; returns True once the clip is complete. Duplicates are ignored."""
        if self.complete:
            return True
        if self._last_idx is not None and frame.frame_idx <= self._last_idx:
            return False
        self._frames.append(frame)
        self._last_idx = frame.frame_idx
        self._post_got += 1
        return self.complete
