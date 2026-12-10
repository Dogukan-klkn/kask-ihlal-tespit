"""In-memory frame buffer and event clip collection (PROJE.md 8.1, FR-15).

Frames only ever live in RAM here; nothing is written to disk unless a violation turns the
collected frames into an evidence package (packager, F6).
"""
from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BufferedFrame:
    frame_idx: int
    timestamp: float
    image: Any  # numpy array in production; opaque here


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

    def append(self, frame_idx: int, timestamp: float, image: Any) -> None:
        with self._lock:
            self._frames.append(BufferedFrame(frame_idx, timestamp, image))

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
