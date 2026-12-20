"""PROJE.md 20.2 scenario tests on synthetic detection sequences.

Each scenario runs association -> track state -> helmet rule frame by frame and, where the
scenario concerns the plate, the OCR consensus on the track's plate history.
"""
from app.association import Detection
from app.ocr.consensus import NO_PLATE, READ, UNREADABLE, OcrBox, consensus, read_crop
from tests.conftest import moto

FRAMES = 10


def ocr(pipeline, track_id, crop_reads):
    state = pipeline.registry.get(track_id)
    o = pipeline.cfg.ocr
    reads = [read_crop([OcrBox(t, c, (0, 0, 100, 20))], o.line_overlap_min) for t, c in crop_reads]
    return consensus(reads, plate_seen=state.plate_frames > 0, consensus_conf_min=o.consensus_conf_min,
                     char_conf_min=o.char_conf_min, min_agreeing_reads=o.min_agreeing_reads)


def test_single_rider_with_helmet_no_violation(pipeline):
    assert pipeline.run([moto(1, heads=(("helmet", 0.9),))] * FRAMES) == []


def test_single_rider_without_helmet(pipeline):
    res = pipeline.run([moto(1, heads=(("no_helmet", 0.88),))] * FRAMES)
    assert len(res) == 1
    d = res[0].details
    assert d["vehicle_class"] == "motorcycle" and d["vehicle_class_ratio"] == 1.0
    assert d["rider_count"] == 1 and d["violator_count"] == 1
    assert res[0].camera_id == "CAM-01"


def test_two_riders_one_without_helmet(pipeline):
    res = pipeline.run([moto(1, heads=(("helmet", 0.91), ("no_helmet", 0.88)))] * FRAMES)
    assert len(res) == 1
    d = res[0].details
    assert d["rider_count"] == 2 and d["violator_count"] == 1
    assert sorted(h["label"] for h in d["heads"]) == ["helmet", "no_helmet"]


def test_three_riders(pipeline):
    heads = (("no_helmet", 0.9), ("helmet", 0.9), ("no_helmet", 0.8))
    res = pipeline.run([moto(1, heads=heads)] * FRAMES)
    assert len(res) == 1
    assert res[0].details["rider_count"] == 3 and res[0].details["violator_count"] == 2


def test_rider_count_is_the_window_mode(pipeline):
    """Decision 93: the most frequent head count in the window, not the maximum (6.6)."""
    both = moto(1, heads=(("helmet", 0.9), ("no_helmet", 0.9)))
    hidden = moto(1, heads=(("no_helmet", 0.9),))
    res = pipeline.run([hidden, both, hidden])
    assert res[0].details["rider_count"] == 1 and res[0].details["violator_count"] == 1
    p2 = type(pipeline)(pipeline.cfg)
    res = p2.run([both, hidden, both])
    assert res[0].details["rider_count"] == 2 and res[0].details["violator_count"] == 1


def test_duplicate_head_boxes_are_one_person(pipeline):
    """Two boxes on the same head (IoU >= head_merge_iou) count once; the confident label stays."""
    from app.association import Detection
    frame = moto(1, heads=(("no_helmet", 0.9),)) + [Detection("helmet", 0.5, (36, 186, 66, 216))]
    res = pipeline.run([frame] * 3)
    assert res[0].details["rider_count"] == 1 and res[0].details["violator_count"] == 1
    # The decision itself still sees the unmerged heads.
    assert pipeline.registry.get(1).window[-1].rider_count == 2


def test_bicycle_without_helmet_no_violation(pipeline):
    assert pipeline.run([moto(1, cls="bicycle", plate=False)] * FRAMES) == []
    assert pipeline.registry.get(1).vehicle_class(pipeline.cfg.decision.vehicle_class_ratio) == "bicycle"


def test_motorcycle_without_plate_is_no_plate(pipeline):
    res = pipeline.run([moto(1, plate=False)] * FRAMES)
    assert len(res) == 1  # the violation is still produced, for manual review
    plate = ocr(pipeline, 1, [])
    assert plate.status == NO_PLATE and plate.text is None


def test_unreadable_plate(pipeline):
    res = pipeline.run([moto(1)] * FRAMES)
    assert len(res) == 1
    plate = ocr(pipeline, 1, [("3?A", 0.4), ("", 0.0), ("4ABC1", 0.5)])
    assert plate.status == UNREADABLE and plate.text is None


def test_readable_plate(pipeline):
    pipeline.run([moto(1)] * FRAMES)
    # Decisions 73, 94: two reads agree on the result and every winning character is >= 0.95.
    plate = ocr(pipeline, 1, [("34ABC12", 0.97), ("34ARC12", 0.93), ("34ABC12", 0.98)])
    assert plate.status == READ and plate.text == "34ABC12"
    # 0.90-level reads were enough before decision 94, not any more.
    plate = ocr(pipeline, 1, [("34ABC12", 0.95), ("34ARC12", 0.91), ("34ABC12", 0.93)])
    assert plate.status == UNREADABLE
    plate = ocr(pipeline, 1, [("34ABC12", 0.97), ("34ARC12", 0.93), ("34ABC12", 0.98)])
    assert plate.status == READ and plate.text == "34ABC12"
    # A single clear read is not enough any more.
    plate = ocr(pipeline, 1, [("34ABC12", 0.99), ("3?A", 0.4)])
    assert plate.status == UNREADABLE and plate.text is None


def test_two_motorcycles_side_by_side(pipeline):
    frames = [moto(1, x=0, heads=(("helmet", 0.9),)) + moto(2, x=110, heads=(("no_helmet", 0.9),))
              for _ in range(FRAMES)]
    res = pipeline.run(frames)
    assert [r.track_id for r in res] == [2]
    assert res[0].details["rider_count"] == 1 and res[0].details["violator_count"] == 1
    # The helmeted neighbour's head was never counted on track 2 and vice versa.
    assert all(o.no_helmet_count == 0 for o in pipeline.registry.get(1).window)


def test_passenger_rider_not_linked_to_motorcycle(pipeline):
    """2 people; the passenger's rider box cannot be linked (coverage 0.05 < 0.30) and the
    passenger has no helmet: the head-level fallback still counts it -> violation, 2 people."""
    frame = [Detection("motorcycle", 0.9, (0, 300, 100, 450), 1),
             Detection("rider", 0.85, (10, 180, 90, 400), 11),
             Detection("helmet", 0.9, (35, 185, 65, 215)),
             Detection("rider", 0.85, (75, 150, 140, 330), 12),
             Detection("no_helmet", 0.85, (80, 155, 110, 185)),
             Detection("plate", 0.8, (30, 420, 70, 440))]
    res = pipeline.run([frame] * FRAMES)
    assert len(res) == 1
    d = res[0].details
    assert d["rider_count"] == 2 and d["violator_count"] == 1
