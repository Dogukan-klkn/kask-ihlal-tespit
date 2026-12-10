"""Common interface for violation rules (PROJE.md 8.5, NFR-07).

A new violation type (wrong direction, red light, stop line...) is added by implementing
ViolationRule; the edge main loop calls every configured rule for every updated track.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..track_state import TrackState


@dataclass(frozen=True)
class FrameContext:
    frame_idx: int
    timestamp: float
    camera_id: str


@dataclass(frozen=True)
class RuleResult:
    violation_type: str
    camera_id: str
    track_id: int
    frame_idx: int        # frame that triggered the decision
    timestamp: float
    evidence_frame_idx: int  # frame to use as original.jpg / annotated.jpg
    details: dict[str, Any] = field(default_factory=dict)  # rule-specific, stored as JSONB


class ViolationRule(ABC):
    violation_type: str

    @abstractmethod
    def update(self, track_state: TrackState, frame_ctx: FrameContext) -> RuleResult | None:
        """Return a result the first time the track violates the rule, else None."""
