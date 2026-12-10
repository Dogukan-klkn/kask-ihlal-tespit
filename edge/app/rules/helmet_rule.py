"""Helmet violation: sliding-window decision on a motorcycle track (PROJE.md 6.4-6.6).

HELMET_VIOLATION when, over the last W frames in which the track was seen,
  * at least K frames have >= 1 no_helmet head counted with conf >= head_count_conf,
  * the mean no_helmet confidence over those frames is >= no_helmet_mean_conf_min,
  * the whole-track class vote says motorcycle (bicycles and undecided tracks never violate).
Produced once per track.
"""
from __future__ import annotations

from collections import Counter

from ..config import DecisionConfig
from ..track_state import FrameObservation, TrackState
from .base import FrameContext, RuleResult, ViolationRule


def violator_count(positive: list[FrameObservation]) -> int:
    """Mode of no_helmet counts over the positive frames; ties go to the larger count."""
    counts = Counter(o.no_helmet_count for o in positive)
    return max(counts, key=lambda c: (counts[c], c))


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
        if len(positive) < self.cfg.min_positive_frames:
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
                # Max over the window: from behind a passenger can hide the driver's head (6.6).
                "rider_count": max(o.rider_count for o in window),
                "violator_count": violator_count(positive),
                "heads": [
                    {"label": h.cls, "conf": round(h.conf, 4),
                     "bbox": [round(v) for v in h.box], "position": None}
                    for h in evidence.heads
                ],
                "decision": {"window": len(window), "positive_frames": len(positive),
                             "mean_conf": round(mean_conf, 4)},
            },
        )
