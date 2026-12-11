from pathlib import Path

import pytest

from common import load_config
from convert_ridesafe import parse_cvat_video_xml, riders_per_motor
from extract_frames import frame_boxes

FIXTURE = Path(__file__).parent / "fixtures" / "ridesafe_mini.xml"


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def parsed(cfg):
    return parse_cvat_video_xml(FIXTURE.read_bytes(), cfg["ridesafe"]["label_map"],
                                cfg["frame_sampling"]["min_box_px"])


def test_meta(parsed):
    assert (parsed["width"], parsed["height"], parsed["step"]) == (1000, 500, 5)
    assert (parsed["start_frame"], parsed["stop_frame"]) == (0, 15)


def test_outside_boxes_and_polylines_are_skipped(parsed):
    labels_f5 = [r["c"] for r in parsed["frames"]["5"]]
    assert "motorcycle" not in labels_f5          # outside="1"
    assert parsed["counts"]["motorcycle"] == 1    # polyline not counted


def test_label_mapping_and_unknown_labels(parsed):
    assert parsed["counts"] == {"motorcycle": 1, "rider": 3, "no_helmet": 1, "helmet": 2, "plate": 1}
    assert parsed["unknown_labels"] == {"car": 1}


def test_boxes_are_clipped_and_tiny_boxes_dropped(parsed):
    helmet_f5 = parsed["frames"]["5"][0]
    assert helmet_f5["b"][0] == 0.0
    assert parsed["dropped_small"] == 1           # 1 px wide plate on frame 10
    assert [r["c"] for r in parsed["frames"]["10"]] == ["rider"]


def test_associations(parsed):
    assert parsed["associations"] == {"77": {"motor_tracks": [0], "rider_tracks": [1, 2]}}
    assert riders_per_motor(parsed["associations"]) == {"2": 1}
    # rider with association_id -1 carries no link
    assert "a" not in parsed["frames"]["10"][0]


def test_plate_text_kept_only_when_present(parsed):
    plate_f0 = [r for r in parsed["frames"]["0"] if r["c"] == "plate"][0]
    assert plate_f0["lp"] == "AB12CD3456"


def test_yolo_conversion(parsed, cfg):
    cls = {n: i for i, n in enumerate(cfg["classes"])}
    boxes = frame_boxes(parsed["frames"]["0"], parsed["width"], parsed["height"], cls)
    moto = [b for b in boxes if b[0] == cls["motorcycle"]][0]
    assert moto == pytest.approx((0, 0.15, 0.6, 0.1, 0.4))
    assert all(0 <= v <= 1 for b in boxes for v in b[1:])


def test_task_export_with_original_size_under_task(cfg):
    """CVAT task exports (some videoset2-4 files) nest original_size inside meta/task."""
    xml = FIXTURE.read_text(encoding="utf-8")
    size = xml[xml.index("    <original_size>"):xml.index("</original_size>") + len("</original_size>\n")]
    task_xml = (xml.replace(size, "").replace("<job>", "<task>")
                .replace("    </job>\n", size.replace("    <", "      <") + "    </task>\n"))
    assert "<task>" in task_xml and task_xml.index("<original_size>") < task_xml.index("</task>")
    d = parse_cvat_video_xml(task_xml.encode(), cfg["ridesafe"]["label_map"], cfg["frame_sampling"]["min_box_px"])
    ref = parse_cvat_video_xml(FIXTURE.read_bytes(), cfg["ridesafe"]["label_map"], cfg["frame_sampling"]["min_box_px"])
    assert (d["width"], d["height"], d["step"]) == (1000, 500, 5)
    assert d["frames"] == ref["frames"]
