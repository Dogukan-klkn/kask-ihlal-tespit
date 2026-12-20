"""Repeat suppression (decision 92): geometry helpers and the pipeline drop."""
from datetime import timedelta

import pytest

from app.repeats import RepeatFilter, closeness, continues, iou, side_by_side
from app.track_state import TrackState
from tests.conftest import moto
from tests.test_pipeline import FPS, frame, make


def hist(*items):
    """frame -> (t, box) from (frame, x, height) with boxes (x, 0, x + 100, height)."""
    return {f: (f / 10, (x, 0.0, x + 100.0, h)) for f, x, h in items}


def test_iou():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 0, 30, 10)) == 0.0
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)


def test_closeness_uses_the_earlier_tracks_last_box_before_the_later_start():
    a = hist((0, 0, 100), (5, 0, 100), (20, 500, 100))     # a also has a box after b starts
    b = hist((8, 50, 120), (9, 60, 120))
    gap, d, r = closeness(a, b)
    assert gap == pytest.approx(0.3)                        # frame 5 -> frame 8
    assert d == pytest.approx(((50 ** 2 + 10 ** 2) ** 0.5) / 110)
    assert r == pytest.approx(100 / 120)
    assert closeness(b, a) == (gap, d, r)                   # order of the arguments does not matter


def test_continues_thresholds(cfg):
    d = cfg.decision                                          # gap 1.0 s, distance 1.0, size 0.7
    a = hist((0, 0, 100))
    assert continues(a, hist((10, 0, 100)), d)                 # exactly 1.0 s later
    assert not continues(a, hist((11, 0, 100)), d)             # 1.1 s
    assert continues(a, hist((5, 100, 100)), d) and not continues(a, hist((5, 101, 100)), d)
    assert continues(a, hist((5, 0, 70)), d) and not continues(a, hist((5, 0, 69)), d)


def test_side_by_side_needs_a_shared_frame_with_different_boxes():
    a = hist((1, 0, 100), (2, 0, 100))
    assert side_by_side(a, hist((2, 200, 100)), 0.5)           # same frame, IoU 0
    assert not side_by_side(a, hist((2, 10, 100)), 0.5)        # same frame, IoU ~0.82: same vehicle
    assert not side_by_side(a, hist((3, 200, 100)), 0.5)       # never in the same frame


# ---------------------------------------------------------------- in the pipeline

def test_new_track_id_on_the_same_motorcycle_gives_no_second_event(cfg):
    p = make(cfg)
    seq = [moto(1)] * 10 + [[]] * 5 + [moto(2, x=20)] * 10    # id change after a 0.4 s gap
    for k, dets in enumerate(seq):
        p.process(frame(k), dets)
    assert p.events_opened == 1 and p.repeats_dropped == 1
    assert "HELMET" in p.registry.get(2).emitted                # the repeat track stays silent


def test_a_later_motorcycle_at_the_same_spot_is_a_new_event(cfg):
    p = make(cfg)
    seq = [moto(1)] * 10 + [[]] * 20 + [moto(2)] * 10         # 1.4 s later
    for k, dets in enumerate(seq):
        p.process(frame(k), dets)
    assert p.events_opened == 2 and p.repeats_dropped == 0


def test_two_motorcycles_side_by_side_both_violate(cfg):
    p = make(cfg)
    for k in range(10):
        p.process(frame(k), moto(1, x=0) + moto(2, x=110))
    assert p.events_opened == 2 and p.repeats_dropped == 0


def test_two_ids_on_one_box_in_the_same_frame_are_one_motorcycle(cfg):
    f = RepeatFilter(cfg.decision)
    first = TrackState(track_id=1, window_seconds=0.45, first_frame=0, last_frame=9, last_timestamp=0.9)
    first.boxes = hist(*[(k, 0, 100) for k in range(10)])
    f.keep(first)
    dup = TrackState(track_id=2, window_seconds=0.45, first_frame=3, last_frame=9, last_timestamp=0.9)
    dup.boxes = hist(*[(k, 5, 100) for k in range(3, 10)])      # same frames, IoU ~0.9: one vehicle
    assert f.repeat_of(dup) is first
    other = TrackState(track_id=3, window_seconds=0.45, first_frame=3, last_frame=9, last_timestamp=0.9)
    other.boxes = hist(*[(k, 90, 100) for k in range(3, 10)])   # same frames, IoU ~0.05: two vehicles
    assert f.repeat_of(other) is None
    assert f.repeat_of(first) is None                            # a track never repeats itself


def test_repeat_logged_through_callback(cfg):
    seen = []
    from app.pipeline import CameraPipeline
    from app.rules.helmet_rule import HelmetRule
    p = CameraPipeline(cfg, [HelmetRule(cfg.decision)], on_repeat=lambda r, f, g, k: seen.append((r.track_id, k)))
    for k, dets in enumerate([moto(1)] * 10 + [moto(2, x=20)] * 10):
        p.process(frame(k), dets)
    assert seen == [(2, 1)]


def state(tid, t0, t1):
    s = TrackState(track_id=tid, window_seconds=0.45, first_frame=0, last_frame=0, last_timestamp=t1)
    s.boxes = {round(t0 * 10): (t0, (0, 0, 100, 100)), round(t1 * 10): (t1, (0, 0, 100, 100))}
    return s


def test_prune_keeps_a_closed_track_while_a_live_track_could_continue_it(cfg):
    f = RepeatFilter(cfg.decision)
    old = state(1, 0.0, 5.0)
    f.keep(old)
    f.prune([state(2, 5.5, 7.0)])            # started 0.5 s after old ended: may still repeat it
    assert f.kept == [old]
    f.prune([state(3, 6.1, 7.0)])            # every live track started > 1.0 s after the end
    assert f.kept == []
    live = state(4, 0.0, 9.0)
    f.keep(live)
    f.prune([live])                           # a live recorded track always stays
    assert f.kept == [live]


def test_pipeline_forgets_recorded_tracks(cfg):
    p = make(cfg)
    seq = [moto(1)] * 10 + [[]] * (int(FPS * cfg.runtime.track_lost_seconds) + 40) + [moto(2, x=500)]
    for k, dets in enumerate(seq):
        p.process(frame(k), dets)
    assert p.repeats.kept == [] and p.registry.get(1) is None
