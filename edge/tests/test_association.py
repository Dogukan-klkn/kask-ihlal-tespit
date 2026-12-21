from app.association import (Detection, associate, coverage, head_region_of_rider,
                             head_region_of_vehicle, iou)
from tests.conftest import moto


def test_geometry_helpers():
    a, b = (0, 0, 10, 10), (5, 0, 15, 10)
    assert iou(a, b) == 50 / 150
    assert coverage(a, b) == 0.5
    assert coverage(a, (0, 0, 0, 0)) == 0.0 and iou((0, 0, 0, 0), (0, 0, 0, 0)) == 0.0
    assert head_region_of_rider((0, 100, 50, 300), 0.5) == (0, 100, 50, 200)
    assert head_region_of_vehicle((0, 300, 100, 450), 1.5) == (0, 75.0, 100, 450)


def test_single_motorcycle_gets_riders_heads_and_plate(cfg):
    groups = associate(moto(1, heads=(("helmet", 0.9), ("no_helmet", 0.8))), cfg.association)
    g = groups[1]
    assert len(g.riders) == 2 and len(g.plates) == 1
    assert sorted(h.cls for h in g.heads) == ["helmet", "no_helmet"]


def test_vehicle_without_track_id_is_ignored(cfg):
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), None)]
    assert associate(dets, cfg.association) == {}


def test_duplicate_track_id_keeps_most_confident_box(cfg):
    dets = [Detection("motorcycle", 0.5, (0, 300, 100, 450), 1),
            Detection("bicycle", 0.9, (0, 300, 100, 450), 1)]
    assert associate(dets, cfg.association)[1].vehicle.cls == "bicycle"


def test_rider_below_overlap_threshold_is_not_attached(cfg):
    # The rider box covers only 10% of the vehicle box (threshold 0.30).
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
            Detection("rider", 0.9, (90, 100, 190, 450), 7)]
    assert associate(dets, cfg.association)[1].riders == []


def test_head_in_lower_part_of_rider_is_not_taken_via_that_rider(cfg):
    # The rider is linked to the vehicle (covers 60% of it) but reaches far to the right; a head
    # centred at 77% of the rider height and outside the vehicle's fallback region is not attached.
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
            Detection("rider", 0.9, (10, 180, 200, 400), 7),
            Detection("no_helmet", 0.9, (155, 335, 185, 365))]
    g = associate(dets, cfg.association)[1]
    assert len(g.riders) == 1 and g.heads == []


def test_head_of_unlinked_rider_uses_fallback_even_if_vehicle_has_riders(cfg):
    """Head-level fallback: the passenger's rider box covers only 5% of the vehicle."""
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
            Detection("rider", 0.9, (10, 180, 90, 400), 7),        # driver, linked
            Detection("helmet", 0.9, (35, 185, 65, 215)),
            Detection("rider", 0.9, (75, 150, 140, 330), 8),       # passenger, not linked
            Detection("no_helmet", 0.9, (80, 155, 110, 185))]
    g = associate(dets, cfg.association)[1]
    assert [r.track_id for r in g.riders] == [7]
    assert sorted(h.cls for h in g.heads) == ["helmet", "no_helmet"]


def test_fallback_region_when_no_rider_is_detected(cfg):
    groups = associate(moto(1, heads=(("no_helmet", 0.9),), riders=False), cfg.association)
    assert [h.cls for h in groups[1].heads] == ["no_helmet"]


def test_head_far_above_vehicle_is_not_attached(cfg):
    # Fallback region reaches 1.5 x 150 px above the vehicle top (y >= 75).
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
            Detection("no_helmet", 0.9, (35, 20, 65, 50))]
    assert associate(dets, cfg.association)[1].heads == []


def test_side_by_side_motorcycles_do_not_share_heads_or_plates(cfg):
    dets = moto(1, x=0, heads=(("no_helmet", 0.9),)) + moto(2, x=110, heads=(("helmet", 0.9),))
    groups = associate(dets, cfg.association)
    assert [h.cls for h in groups[1].heads] == ["no_helmet"]
    assert [h.cls for h in groups[2].heads] == ["helmet"]
    assert len(groups[1].plates) == 1 and len(groups[2].plates) == 1
    assert sum(len(g.heads) for g in groups.values()) == 2


def test_overlapping_vehicles_assign_each_object_once(cfg):
    # Two vehicles overlap; a head lying in both regions goes to exactly one of them, a plate to neither.
    dets = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
            Detection("motorcycle", 0.9, (60, 300, 160, 450), 2),
            Detection("no_helmet", 0.9, (70, 200, 100, 230)),  # centre x 85: 25 px from #2, 35 from #1
            Detection("plate", 0.8, (70, 420, 90, 440))]
    groups = associate(dets, cfg.association)
    assert sum(len(g.heads) for g in groups.values()) == 1
    assert len(groups[2].heads) == 1  # nearer region centre wins when overlaps tie
    assert all(g.plates == [] and len(g.shared_plates) == 1 for g in groups.values())


def test_plate_of_a_neighbour_is_not_given_to_the_violator(cfg):
    # Decision 98, boxes from the CAM-01 demo video: the violator (#54) leaves the frame on the right and
    # its box overlaps the neighbour's (#73), whose plate centre then lies in both boxes.
    plate = Detection("plate", 0.9, (2316, 900, 2420, 970))
    own = Detection("plate", 0.9, (2512, 880, 2560, 930))
    violator = Detection("motorcycle", 0.72, (2284, 620, 2560, 1150), 54)
    neighbour = Detection("motorcycle", 0.77, (2043, 600, 2508, 1150), 73)
    groups = associate([violator, neighbour, plate, own], cfg.association)
    assert groups[54].plates == [own] and groups[73].plates == []
    # Once the boxes no longer both contain it, the plate goes to its owner again.
    apart = Detection("motorcycle", 0.72, (2430, 620, 2560, 1150), 54)
    assert associate([apart, neighbour, plate], cfg.association)[73].plates == [plate]
