"""Per-camera processing of detected frames (PROJE.md 6, 7.2, 8.1, 6.7).

For every processed frame: association -> track states -> violation rules; plate crops are
kept per track; frames live only in the RAM ring buffer. A violation opens a pending event
(original + annotated image, pre-event frames); the event is handed to the finalizer once
post_event_seconds of further frames are collected (6.7). A violation whose track continues
a track with a recorded violation is dropped before any event, clip or OCR (decision 92).
Closed tracks feed the hourly counts. Nothing touches the disk here.
"""
from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .association import Detection, VehicleGroup, associate
from .capture import Frame
from .config import EdgeConfig
from .counts import HourlyCounts
from .evidence.annotate import Overlay, draw, format_plate
from .evidence.ring_buffer import BufferedFrame, EventClip, FrameRingBuffer
from .ocr.crops import CropKeeper, PlateCrop
from .repeats import RepeatFilter
from .rules.base import FrameContext, RuleResult, ViolationRule
from .rules.helmet_rule import window_can_fire
from .track_state import FrameObservation, TrackRegistry, TrackState, frames_fitting_window

log = logging.getLogger(__name__)


@dataclass
class PendingEvent:
    event_id: str
    result: RuleResult
    occurred_at: datetime
    decided_mono: float
    original: np.ndarray
    overlays: list[Overlay]
    clip: EventClip

    @property
    def annotated(self) -> np.ndarray:
        """Drawn on demand (by the finalizer), so a waiting event holds one full image, not two."""
        return draw(self.original, self.overlays)


@dataclass
class FinalizeJob:
    """Everything the finalizer needs; no reference back into the pipeline's mutable state."""
    event: PendingEvent
    crops: list[PlateCrop]
    plate_seen: bool
    clip_frames: list[BufferedFrame] = field(default_factory=list)


class RateMeter:
    """Processing FPS over fixed reporting periods (decisions 58, 64: log real FPS)."""

    def __init__(self, period: float) -> None:
        self.period = period
        self._start: float | None = None
        self._frames = 0
        self.fps: float | None = None

    def tick(self, now: float) -> float | None:
        """Count a frame; returns the FPS of a period that just ended, else None."""
        if self._start is None:
            self._start = now
        self._frames += 1
        elapsed = now - self._start
        if elapsed >= self.period:
            self.fps = (self._frames - 1) / elapsed if self._frames > 1 else 0.0
            self._start, self._frames = now, 1
            return self.fps
        return None


def evidence_overlays(obs: FrameObservation) -> list[Overlay]:
    return [Overlay(obs.vehicle)] + [Overlay(h) for h in obs.heads] + [Overlay(p) for p in obs.plates]


def find_observation(state: TrackState, frame_idx: int) -> FrameObservation | None:
    return next((o for o in reversed(state.window) if o.frame_idx == frame_idx), None)


class CameraPipeline:
    def __init__(self, cfg: EdgeConfig, rules: Sequence[ViolationRule], counts: HourlyCounts | None = None,
                 new_event_id: Callable[[], str] = lambda: str(uuid.uuid4()),
                 on_event: Callable[[PendingEvent, Frame, VehicleGroup], None] | None = None,
                 on_repeat: Callable[[RuleResult, Frame, VehicleGroup, int], None] | None = None) -> None:
        self.cfg = cfg
        self.rules = list(rules)
        self.counts = counts
        self.new_event_id = new_event_id
        self.on_event = on_event  # measurement log (event, decision frame, vehicle group)
        self.on_repeat = on_repeat  # measurement log (dropped result, frame, group, track it repeats)
        self.repeats = RepeatFilter(cfg.decision)
        self.repeats_dropped = 0
        self.registry = TrackRegistry(cfg.decision.window_seconds, cfg.decision.head_count_conf)
        self.ring = FrameRingBuffer(cfg.camera.target_fps, cfg.evidence.buffer_seconds)
        self.crops: dict[int, CropKeeper] = {}
        self.first_seen: dict[int, datetime] = {}
        self.pending: list[PendingEvent] = []
        self.plate_texts: dict[int, str] = {}  # track -> plate text once OCR has READ it (stream overlay)
        self.meter = RateMeter(cfg.runtime.fps_log_seconds)
        self.last_groups: dict[int, VehicleGroup] = {}
        self.events_opened = 0

    # ------------------------------------------------------------------ per frame
    def process(self, frame: Frame, detections: list[Detection]) -> list[FinalizeJob]:
        current = self.ring.append(frame.idx, frame.mono, frame.image)
        groups = associate(detections, self.cfg.association)
        self.last_groups = groups
        states = self.registry.update(frame.idx, frame.mono, groups)
        ctx = FrameContext(frame.idx, frame.mono, self.cfg.camera.id)

        # Post-event frames for events opened on earlier frames.
        for ev in self.pending:
            ev.clip.add(current)

        for state in states:
            tid = state.track_id
            self.first_seen.setdefault(tid, frame.wall)
            group = groups[tid]
            if group.plates:
                plate = max(group.plates, key=lambda p: p.conf)
                self.crops.setdefault(tid, CropKeeper(self.cfg.ocr.best_n_crops)).add(
                    frame.idx, frame.image, plate.box, plate.conf)
            for rule in self.rules:
                result = rule.update(state, ctx)
                if result is not None:
                    self._decide(result, state, frame)

        jobs = self._complete_events()
        self._close_lost_tracks(frame.mono)
        self._report_rate(frame.mono)
        return jobs

    def _decide(self, result: RuleResult, state: TrackState, frame: Frame) -> None:
        earlier = self.repeats.repeat_of(state)
        if earlier is None:
            self.repeats.keep(state)
            self._open_event(result, state, frame)
            return
        # The rule has marked the track as emitted, so it will not produce a violation again.
        self.repeats_dropped += 1
        if self.on_repeat is not None:
            self.on_repeat(result, frame, self.last_groups[state.track_id], earlier.track_id)
        log.info("camera %s: %s violation on track %d dropped, repeat of track %d", self.cfg.camera.id,
                 result.violation_type, result.track_id, earlier.track_id)

    def _open_event(self, result: RuleResult, state: TrackState, frame: Frame) -> None:
        buffered = self.ring.get(result.evidence_frame_idx)
        obs = find_observation(state, result.evidence_frame_idx)
        image = buffered.image if buffered is not None else frame.image
        overlays = evidence_overlays(obs) if obs is not None else []
        ev = PendingEvent(
            event_id=self.new_event_id(), result=result, occurred_at=frame.wall, decided_mono=frame.mono,
            original=image, overlays=overlays,
            clip=EventClip(self.ring.snapshot(), self.cfg.camera.target_fps, self.cfg.evidence.post_event_seconds))
        self.pending.append(ev)
        self.events_opened += 1
        if self.on_event is not None:
            self.on_event(ev, frame, self.last_groups[state.track_id])
        log.info("camera %s: %s violation on track %d (event %s, %s)", self.cfg.camera.id,
                 result.violation_type, result.track_id, ev.event_id, result.details.get("decision"))

    def _complete_events(self) -> list[FinalizeJob]:
        jobs, still = [], []
        for ev in self.pending:
            if ev.clip.complete:
                jobs.append(self._job(ev))
            else:
                still.append(ev)
        self.pending = still
        return jobs

    def _job(self, ev: PendingEvent) -> FinalizeJob:
        tid = ev.result.track_id
        keeper = self.crops.get(tid)
        state = self.registry.get(tid)
        plate_seen = (state.plate_frames > 0) if state is not None else bool(keeper and keeper.seen)
        return FinalizeJob(ev, keeper.best() if keeper else [], plate_seen, ev.clip.frames)

    def flush(self) -> list[FinalizeJob]:
        """Hand over every pending event now (shutdown): a shorter clip beats a lost violation."""
        jobs = [self._job(ev) for ev in self.pending]
        self.pending = []
        return jobs

    def _close_lost_tracks(self, now: float) -> None:
        pending_tracks = {ev.result.track_id for ev in self.pending}
        lost = [s for s in self.registry.tracks.values()
                if now - s.last_timestamp >= self.cfg.runtime.track_lost_seconds]
        for state in lost:
            tid = state.track_id
            if tid in pending_tracks:
                continue  # its crops are still needed by the pending event
            self._count(state)
            self.registry.remove(tid)
            self.crops.pop(tid, None)
            self.first_seen.pop(tid, None)
            self.plate_texts.pop(tid, None)
        self.repeats.prune(self.registry.tracks.values())

    def _count(self, state: TrackState) -> None:
        if self.counts is None or state.frames_seen < self.cfg.decision.min_frames:
            return
        cls = state.vehicle_class(self.cfg.decision.vehicle_class_ratio)
        first = self.first_seen.get(state.track_id)
        if cls is not None and first is not None:
            self.counts.add(cls, first)

    def _report_rate(self, now: float) -> None:
        fps = self.meter.tick(now)
        if fps is None:
            return
        d = self.cfg.decision
        fit = frames_fitting_window(d.window_seconds, fps)
        if window_can_fire(d, fps):
            log.info("camera %s: %.1f FPS processed; %d frames fit in the %.2f s decision window",
                     self.cfg.camera.id, fps, fit, d.window_seconds)
        else:
            log.warning("camera %s: %.1f FPS processed; only %d frames fit in the %.2f s window but "
                        "min_frames is %d: the helmet rule cannot trigger at this rate",
                        self.cfg.camera.id, fps, fit, d.window_seconds, d.min_frames)

    # ------------------------------------------------------------------ live view
    def overlay(self, image: np.ndarray) -> np.ndarray:
        """Current detections drawn on the frame for the MJPEG stream (6.8)."""
        overlays: list[Overlay] = []
        for tid, g in self.last_groups.items():
            overlays.append(Overlay(g.vehicle, text=f"{g.vehicle.cls.upper()} #{tid}"))
            overlays += [Overlay(h) for h in g.heads]
            text = self.plate_texts.get(tid)
            overlays += [Overlay(p, text=format_plate(text) if text else None) for p in g.plates]
        return draw(image, overlays)
