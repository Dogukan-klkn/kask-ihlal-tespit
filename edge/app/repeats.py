"""Repeat suppression: one violation per motorcycle across track id changes (decision 92).

ByteTrack can give one motorcycle a new id after a short loss. A new violation is dropped when
its track continues a track whose violation was already recorded:
  * from the earlier track's last box before the later one starts to the later one's first box:
    gap <= repeat_gap_seconds, centre distance / mean box height <= repeat_distance and
    smaller / larger box height >= repeat_size_ratio;
  * and the two tracks were never seen in the same frame as two different boxes
    (IoU < repeat_same_iou), which would make them two vehicles.
Only what is known at the moment of the decision is used. Reference: ml/evaluate/eval_system.py
drop_repeats(method="apart").
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from .config import DecisionConfig
from .track_state import TIME_EPS, TrackState

Box = tuple[float, float, float, float]
History = Mapping[int, tuple[float, Box]]  # frame index -> (timestamp, vehicle box)


def iou(a: Box, b: Box) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def closeness(a: History, b: History) -> tuple[float, float, float]:
    """(seconds between, centre distance / mean box height, height ratio), from the earlier track's last
    box at or before the later track's first frame to that first box."""
    if min(a) > min(b):
        a, b = b, a
    f0 = min(b)
    t_prev, p = a[max(f for f in a if f <= f0)]
    t0, q = b[f0]
    hp, hq = p[3] - p[1], q[3] - q[1]
    d = (((p[0] + p[2] - q[0] - q[2]) / 2) ** 2 + ((p[1] + p[3] - q[1] - q[3]) / 2) ** 2) ** 0.5
    return t0 - t_prev, d / ((hp + hq) / 2), min(hp, hq) / max(hp, hq)


def continues(a: History, b: History, cfg: DecisionConfig) -> bool:
    gap, d, r = closeness(a, b)
    return gap <= cfg.repeat_gap_seconds + TIME_EPS and d <= cfg.repeat_distance and r >= cfg.repeat_size_ratio


def side_by_side(a: History, b: History, same_iou: float) -> bool:
    """Both tracks have a box in the same frame and the boxes are different objects."""
    return any(iou(a[f][1], b[f][1]) < same_iou for f in a.keys() & b.keys())


class RepeatFilter:
    """Tracks with a recorded violation; their box history is kept as long as a repeat is possible."""

    def __init__(self, cfg: DecisionConfig) -> None:
        self.cfg = cfg
        self.kept: list[TrackState] = []

    def repeat_of(self, state: TrackState) -> TrackState | None:
        """The recorded track that `state` continues, or None when its violation is new."""
        b = state.boxes
        for k in self.kept:
            if k is not state and continues(k.boxes, b, self.cfg) and not side_by_side(k.boxes, b, self.cfg.repeat_same_iou):
                return k
        return None

    def keep(self, state: TrackState) -> None:
        self.kept.append(state)

    def prune(self, live: Iterable[TrackState]) -> None:
        """Forget a closed track once every live track started more than repeat_gap_seconds after its end.
        Later tracks start later still, so none of them can continue it."""
        live = list(live)
        ids = {id(s) for s in live}
        starts = [s.first_timestamp for s in live]
        self.kept = [k for k in self.kept if id(k) in ids
                     or any(t <= k.last_timestamp + self.cfg.repeat_gap_seconds + TIME_EPS for t in starts)]
