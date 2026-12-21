from app.association import Detection, VehicleGroup
import pytest

from app.track_state import TrackRegistry, frames_fitting_window


def group(cls="motorcycle", heads=(), plates=()):
    return VehicleGroup(vehicle=Detection(cls, 0.9, (0, 300, 100, 450), 1),
                        heads=[Detection(c, conf, (0, 0, 10, 10)) for c, conf in heads],
                        plates=[Detection("plate", 0.8, (30, 420, 70, 440)) for _ in plates])


def test_window_keeps_frames_seen_in_the_last_seconds_and_counts_heads():
    reg = TrackRegistry(window_seconds=2.5, head_count_conf=0.25)
    for i in range(5):
        reg.update(i * 10, float(i), {1: group(heads=[("no_helmet", 0.9), ("helmet", 0.2), ("helmet", 0.5)])})
    s = reg.get(1)
    assert [o.frame_idx for o in s.window] == [20, 30, 40]  # t = 2, 3, 4: 4 - 2 < 2.5
    o = s.window[-1]
    assert o.rider_count == 2  # the 0.2 head is below head_count_conf
    assert o.no_helmet_count == 1 and o.no_helmet_max_conf == 0.9
    assert s.first_frame == 0 and s.last_frame == 40 and s.frames_seen == 5


def test_class_vote_over_whole_track():
    reg = TrackRegistry(0.45, 0.25)
    for i in range(10):
        reg.update(i, i, {1: group("motorcycle" if i < 7 else "bicycle")})
    s = reg.get(1)
    assert s.class_ratio("motorcycle") == 0.7
    assert s.vehicle_class(0.7) == "motorcycle"
    assert s.vehicle_class(0.8) is None  # undecided
    for i in range(10, 40):
        reg.update(i, i, {1: group("bicycle")})
    assert s.vehicle_class(0.7) == "bicycle"


def test_empty_track_has_no_class():
    reg = TrackRegistry(0.45, 0.25)
    reg.update(0, 0.0, {1: group()})
    s = reg.get(1)
    s.class_votes.clear()
    assert s.class_ratio("motorcycle") == 0.0 and s.vehicle_class(0.7) is None


def test_plate_frames_and_track_expiry():
    reg = TrackRegistry(0.45, 0.25)
    reg.update(0, 0.0, {1: group(plates=[1]), 2: group()})
    reg.update(1, 0.1, {2: group()})
    assert reg.get(1).plate_frames == 1 and reg.get(2).plate_frames == 0
    assert [s.track_id for s in reg.unseen_since(5, max_missing_frames=3)] == [1, 2]
    assert [s.track_id for s in reg.unseen_since(5, max_missing_frames=4)] == [1]
    assert reg.remove(1).track_id == 1 and reg.get(1) is None and reg.remove(1) is None


def test_shared_plate_counts_as_seen_but_is_not_kept_as_the_vehicles_plate():
    g = group()
    g.shared_plates = [Detection("plate", 0.8, (30, 420, 70, 440))]
    reg = TrackRegistry(0.45, 0.25)
    reg.update(0, 0.0, {1: g})
    assert reg.get(1).plate_frames == 1 and reg.get(1).window[-1].plates == ()  # UNREADABLE, not NO_PLATE


def test_window_uses_frame_time_not_frame_count():
    """A long gap empties the window even though few frames passed (decision 57)."""
    reg = TrackRegistry(0.45, 0.25)
    for t in (0.0, 0.1, 0.2):
        reg.update(int(t * 10), t, {1: group()})
    reg.update(3, 2.0, {1: group()})  # seen again 1.8 s later
    assert [o.timestamp for o in reg.get(1).window] == [2.0]


@pytest.mark.parametrize("seconds,fps,frames", [(0.45, 15, 7), (0.45, 5, 3), (0.4, 10, 4), (1.0, 15, 15)])
def test_frames_fitting_window(seconds, fps, frames):
    assert frames_fitting_window(seconds, fps) == frames
    assert frames_fitting_window(seconds, 0) == 0
