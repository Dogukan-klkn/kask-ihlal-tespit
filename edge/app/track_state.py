"""Per-vehicle track history: class votes (6.4) and the sliding window of head counts (6.5).

The window holds the last W frames in which the track was *seen*, so frames where the
vehicle is hidden or missed do not break the decision (frame-drop tolerance).
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

from .association import Detection, VehicleGroup


@dataclass(frozen=True)
class FrameObservation:
    frame_idx: int
    timestamp: float
    vehicle: Detection
    heads: tuple[Detection, ...]  # heads counted with conf >= head_count_conf
    plates: tuple[Detection, ...]

    @property
    def rider_count(self) -> int:
        return len(self.heads)

    @property
    def no_helmet_heads(self) -> tuple[Detection, ...]:
        return tuple(h for h in self.heads if h.cls == "no_helmet")

    @property
    def no_helmet_count(self) -> int:
        return len(self.no_helmet_heads)

    @property
    def no_helmet_max_conf(self) -> float:
        return max((h.conf for h in self.no_helmet_heads), default=0.0)


@dataclass
class TrackState:
    track_id: int
    window_frames: int
    first_frame: int
    last_frame: int
    last_timestamp: float
    class_votes: Counter = field(default_factory=Counter)
    plate_frames: int = 0  # frames in which a plate box was associated (NO_PLATE vs UNREADABLE)
    emitted: set[str] = field(default_factory=set)  # violation types already produced
    window: deque[FrameObservation] = field(init=False)

    def __post_init__(self) -> None:
        self.window = deque(maxlen=self.window_frames)

    @property
    def frames_seen(self) -> int:
        return sum(self.class_votes.values())

    def add(self, obs: FrameObservation) -> None:
        self.window.append(obs)
        self.class_votes[obs.vehicle.cls] += 1
        self.last_frame = obs.frame_idx
        self.last_timestamp = obs.timestamp
        if obs.plates:
            self.plate_frames += 1

    def class_ratio(self, cls: str) -> float:
        n = self.frames_seen
        return self.class_votes[cls] / n if n else 0.0

    def vehicle_class(self, min_ratio: float) -> str | None:
        """Majority vote over the whole track; None when no class reaches min_ratio (6.4)."""
        for cls in ("motorcycle", "bicycle"):
            if self.class_ratio(cls) >= min_ratio:
                return cls
        return None


class TrackRegistry:
    """Track states of one camera, updated once per processed frame."""

    def __init__(self, window_frames: int, head_count_conf: float) -> None:
        self.window_frames = window_frames
        self.head_count_conf = head_count_conf
        self.tracks: dict[int, TrackState] = {}

    def update(self, frame_idx: int, timestamp: float,
               groups: dict[int, VehicleGroup]) -> list[TrackState]:
        updated = []
        for tid, g in groups.items():
            state = self.tracks.get(tid)
            if state is None:
                state = TrackState(track_id=tid, window_frames=self.window_frames,
                                   first_frame=frame_idx, last_frame=frame_idx,
                                   last_timestamp=timestamp)
                self.tracks[tid] = state
            heads = tuple(h for h in g.heads if h.conf >= self.head_count_conf)
            state.add(FrameObservation(frame_idx, timestamp, g.vehicle, heads, tuple(g.plates)))
            updated.append(state)
        return updated

    def get(self, track_id: int) -> TrackState | None:
        return self.tracks.get(track_id)

    def unseen_since(self, frame_idx: int, max_missing_frames: int) -> list[TrackState]:
        """Tracks not seen for more than max_missing_frames frames (caller decides the limit)."""
        return [s for s in self.tracks.values() if frame_idx - s.last_frame > max_missing_frames]

    def remove(self, track_id: int) -> TrackState | None:
        return self.tracks.pop(track_id, None)
