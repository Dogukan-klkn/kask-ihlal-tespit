import pytest

from common import PrepError, class_ids, load_config, read_yolo, write_yolo
from prelabel import (append_labels, containment, map_predictions, merge, model_to_target_ids,
                      remove_appended)


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def cls(cfg):
    return class_ids(cfg)


def test_pretrained_map_uses_original_coco_ids(cfg, cls):
    id_map = model_to_target_ids(cfg["class_maps"]["coco_pretrained_model"], ["bicycle"], cls)
    assert id_map == {1: cls["bicycle"]}  # COCO model: 1 = bicycle (not 0, not 3)


def test_two_coco_maps_differ(cfg):
    pre = cfg["class_maps"]["coco_pretrained_model"]
    exp = cfg["class_maps"]["coco_subset_export"]
    assert pre[1] == "bicycle" and pre[3] == "motorcycle"
    assert exp[0] == "bicycle" and exp[1] == "motorcycle"
    assert pre[1] != exp[1]  # same id, different class: never interchangeable


def test_only_add_classes_are_mapped(cfg, cls):
    id_map = model_to_target_ids(cfg["class_maps"]["coco_pretrained_model"], ["bicycle"], cls)
    raw = [(1, 0.9, (0.1, 0.1, 0.2, 0.2)),   # bicycle
           (3, 0.9, (0.5, 0.5, 0.6, 0.6)),   # motorcycle: not an add_class
           (0, 0.9, (0.3, 0.3, 0.4, 0.4)),   # person: never used
           (1, 0.4, (0.7, 0.7, 0.8, 0.8))]   # below conf_min
    preds = map_predictions(raw, id_map, 0.5)
    assert preds == [(cls["bicycle"], 0.9, (0.1, 0.1, 0.2, 0.2))]


def test_unknown_add_class_fails(cfg, cls):
    with pytest.raises(PrepError):
        model_to_target_ids(cfg["class_maps"]["coco_pretrained_model"], ["scooter"], cls)


def test_bicycle_overlapping_existing_motorcycle_is_dropped(cls):
    b, m = cls["bicycle"], cls["motorcycle"]
    existing = [(m, 0.15, 0.15, 0.1, 0.1)]                         # xyxy 0.1..0.2
    preds = [(b, 0.9, (0.1, 0.1, 0.2, 0.2)),                       # IoU 1.0 with motorcycle
             (b, 0.8, (0.6, 0.6, 0.7, 0.7))]                       # free
    add = merge(existing, preds, {b: {b, m}}, 0.5)
    assert len(add) == 1 and add[0][0] == b
    assert add[0][1:] == pytest.approx((0.65, 0.65, 0.1, 0.1))


def test_duplicate_predictions_and_same_class_dedup(cls):
    b = cls["bicycle"]
    existing = [(b, 0.15, 0.15, 0.1, 0.1)]
    preds = [(b, 0.9, (0.1, 0.1, 0.2, 0.2)),      # duplicates an existing bicycle
             (b, 0.9, (0.6, 0.6, 0.7, 0.7)),
             (b, 0.7, (0.61, 0.6, 0.71, 0.7))]    # duplicate of the previous prediction
    add = merge(existing, preds, {}, 0.5)
    assert len(add) == 1


def test_existing_lines_are_never_rewritten(tmp_path, cls):
    lab = tmp_path / "x.txt"
    original = "2 0.500000 0.500000 0.100000 0.200000\n3 0.510000 0.420000 0.020000 0.030000\n"
    lab.write_text(original, encoding="utf-8")
    append_labels(lab, [(cls["bicycle"], 0.1, 0.1, 0.05, 0.05)])
    text = lab.read_text(encoding="utf-8")
    assert text.startswith(original)
    assert len(read_yolo(lab)) == 3


def test_append_to_file_without_trailing_newline(tmp_path, cls):
    lab = tmp_path / "y.txt"
    lab.write_text("2 0.5 0.5 0.1 0.2", encoding="utf-8")
    append_labels(lab, [(cls["bicycle"], 0.1, 0.1, 0.05, 0.05)])
    assert len(read_yolo(lab)) == 2


def test_append_nothing_leaves_file_untouched(tmp_path):
    lab = tmp_path / "z.txt"
    write_yolo(lab, [])
    append_labels(lab, [])
    assert lab.read_text(encoding="utf-8") == ""


def test_containment_ratio():
    assert containment((0.1, 0.1, 0.2, 0.2), (0.0, 0.0, 0.5, 0.5)) == pytest.approx(1.0)
    assert containment((0.0, 0.0, 0.2, 0.2), (0.1, 0.0, 0.5, 0.5)) == pytest.approx(0.5)


def test_bicycle_inside_motorcycle_box_is_dropped_even_with_low_iou(cls):
    b, m = cls["bicycle"], cls["motorcycle"]
    existing = [(m, 0.5, 0.5, 0.4, 0.4)]                  # xyxy 0.3..0.7
    pred = [(b, 0.9, (0.45, 0.5, 0.55, 0.7))]             # fully inside, IoU ~0.12
    assert merge(existing, pred, {b: {b, m}}, 0.5) != []  # IoU rule alone keeps it
    assert merge(existing, pred, {b: {b, m}}, 0.5, {b: {m: 0.6}}) == []


def test_partial_overlap_below_containment_limit_is_kept(cls):
    b, m = cls["bicycle"], cls["motorcycle"]
    existing = [(m, 0.5, 0.5, 0.2, 0.2)]                  # xyxy 0.4..0.6
    pred = [(b, 0.9, (0.5, 0.4, 0.8, 0.6))]               # 1/3 inside
    assert len(merge(existing, pred, {b: {b, m}}, 0.5, {b: {m: 0.6}})) == 1


def test_undo_restores_the_original_file_exactly(tmp_path, cls):
    lab = tmp_path / "u.txt"
    original = "2 0.500000 0.500000 0.100000 0.200000\n"
    lab.write_text(original, encoding="utf-8")
    append_labels(lab, [(cls["bicycle"], 0.1, 0.1, 0.05, 0.05)] * 2)
    remove_appended(lab, 2, {cls["bicycle"]})
    assert lab.read_text(encoding="utf-8") == original


def test_undo_refuses_to_remove_non_prelabel_lines(tmp_path, cls):
    lab = tmp_path / "v.txt"
    lab.write_text("2 0.5 0.5 0.1 0.2\n", encoding="utf-8")
    with pytest.raises(PrepError):
        remove_appended(lab, 1, {cls["bicycle"]})
