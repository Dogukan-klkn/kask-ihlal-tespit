"""Helmet violation: time-window decision on a motorcycle track (PROJE.md 6.4-6.6, decision 57).

HELMET_VIOLATION when, over the n frames in which the track was seen during the last
window_seconds (the window does not have to be full),
  * at least max(min_frames, ceil(min_positive_ratio * n)) frames have >= 1 no_helmet head
    counted with conf >= head_count_conf,
  * the mean no_helmet confidence over those frames is >= no_helmet_mean_conf_min,
  * the whole-track class vote says motorcycle (bicycles and undecided tracks never violate).
Produced once per track. Person counts (decision 93): head boxes overlapping by IoU >=
head_merge_iou are merged per frame (the most confident box and its label stay); riders = mode
over the window, violators = mode of merged no_helmet heads over the positive frames, at least 1;
ties go to the larger count; riders >= violators. The decision itself uses the unmerged heads.
"""
from __future__ import annotations

import math
from collections import Counter

from ..association import Detection
from ..config import DecisionConfig
from ..repeats import iou
from ..track_state import TIME_EPS, FrameObservation, TrackState, frames_fitting_window
from .base import FrameContext, RuleResult, ViolationRule


def mode(values: list[int]) -> int:
    """Most frequent value; ties go to the larger one."""
    counts = Counter(values)
    return max(counts, key=lambda c: (counts[c], c))


def merge_heads(heads: tuple[Detection, ...], same_iou: float) -> list[Detection]:
    """Overlapping head boxes are one head: the most confident box and its label stay."""
    out: list[Detection] = []
    for h in sorted(heads, key=lambda h: -h.conf):
        if all(iou(h.box, k.box) < same_iou for k in out):
            out.append(h)
    return out


def person_counts(window: list[FrameObservation], same_iou: float) -> tuple[int, int]:
    """(rider_count, violator_count) of a violation (decision 93)."""
    merged = [merge_heads(o.heads, same_iou) for o in window]
    violators = max(1, mode([sum(h.cls == "no_helmet" for h in m)
                             for m, o in zip(merged, window) if o.no_helmet_count >= 1]))
    return max(violators, mode([len(m) for m in merged])), violators


def required_positive_frames(cfg: DecisionConfig, n: int) -> int:
    return max(cfg.min_frames, math.ceil(cfg.min_positive_ratio * n - TIME_EPS))


def window_can_fire(cfg: DecisionConfig, fps: float) -> bool:
    """False when, at this processing rate, the window can never hold min_frames frames.

    The runtime logs a warning in that case: the rule would silently never trigger.
    """
    return frames_fitting_window(cfg.window_seconds, fps) >= cfg.min_frames


class HelmetRule(ViolationRule):
    violation_type = "HELMET"

    def __init__(self, cfg: DecisionConfig) -> None:
        if cfg.head_count_conf is None:
            raise ValueError("decision.head_count_conf must be resolved (load the config via EdgeConfig)")
        self.cfg = cfg

    def update(self, track_state: TrackState, frame_ctx: FrameContext) -> RuleResult | None:
        if self.violation_type in track_state.emitted:
            return None
        window = list(track_state.window)
        positive = [o for o in window if o.no_helmet_count >= 1]
        required = required_positive_frames(self.cfg, len(window))
        if len(positive) < required:
            return None
        # Each positive frame contributes its most confident counted no_helmet head.
        mean_conf = sum(o.no_helmet_max_conf for o in positive) / len(positive)
        if mean_conf < self.cfg.no_helmet_mean_conf_min:
            return None
        vehicle_class = track_state.vehicle_class(self.cfg.vehicle_class_ratio)
        if vehicle_class != "motorcycle":
            return None

        track_state.emitted.add(self.violation_type)
        # Evidence frame: the positive frame with the clearest no_helmet head (latest on ties).
        evidence = max(positive, key=lambda o: (o.no_helmet_max_conf, o.frame_idx))
        riders, violators = person_counts(window, self.cfg.head_merge_iou)
        return RuleResult(
            violation_type=self.violation_type,
            camera_id=frame_ctx.camera_id,
            track_id=track_state.track_id,
            frame_idx=frame_ctx.frame_idx,
            timestamp=frame_ctx.timestamp,
            evidence_frame_idx=evidence.frame_idx,
            details={
                "vehicle_class": vehicle_class,
                "vehicle_class_ratio": round(track_state.class_ratio(vehicle_class), 4),
                "rider_count": riders,
                "violator_count": violators,
                "heads": [
                    {"label": h.cls, "conf": round(h.conf, 4),
                     "bbox": [round(v) for v in h.box], "position": None}
                    for h in evidence.heads
                ],
                "decision": {"window": len(window), "positive_frames": len(positive),
                             "required": required, "window_seconds": self.cfg.window_seconds,
                             "mean_conf": round(mean_conf, 4)},
            },
        )
