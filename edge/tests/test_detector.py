"""Detector wrapper: interface contract checks and conversion of tracker output to Detection."""
import json
import logging

import numpy as np
import pytest

from app.config import ModelConfig
from app.detector import CLASS_NAMES, ModelContractError, YoloDetector, check_contract, ordered_names

CFG = ModelConfig(detector="models/x.pt", imgsz=1280, half=True, det_conf=0.25, tracker="bytetrack.yaml")
SIDE = {"ultralytics_version": "8.4.183",
        "interface": {"class_names": list(CLASS_NAMES), "imgsz": 1280, "ultralytics_version": "8.4.183",
                      "recommended_conf": {"det_conf": 0.25}}}


class T:
    """Minimal stand-in for a torch tensor."""

    def __init__(self, v):
        self.v = np.asarray(v)

    def cpu(self):
        return self

    def numpy(self):
        return self.v


class Boxes:
    def __init__(self, xyxy, conf, cls, ids):
        self.xyxy, self.conf, self.cls = T(xyxy), T(conf), T(cls)
        self.id = None if ids is None else T(ids)

    def __len__(self):
        return len(self.conf.v)


class FakeYolo:
    def __init__(self, boxes, names=None):
        self.names = names or dict(enumerate(CLASS_NAMES))
        self.boxes = boxes
        self.kwargs = None

    def track(self, image, **kw):
        self.kwargs = kw
        return [type("R", (), {"boxes": self.boxes})()]


def weights(tmp_path, sidecar=SIDE):
    w = tmp_path / "m.pt"
    w.write_bytes(b"x")
    if sidecar is not None:
        w.with_suffix(".json").write_text(json.dumps(sidecar), encoding="utf-8")
    return w


def test_track_converts_boxes_and_passes_config(tmp_path):
    yolo = FakeYolo(Boxes([[1, 2, 3, 4], [5, 6, 7, 8]], [0.9, 0.4], [0, 4], [7, 9]))
    det = YoloDetector(CFG, weights(tmp_path), loader=lambda w: (yolo, "8.4.183"))
    out = det.track(np.zeros((10, 10, 3), np.uint8))
    assert [(d.cls, d.conf, d.box, d.track_id) for d in out] == [
        ("motorcycle", pytest.approx(0.9), (1.0, 2.0, 3.0, 4.0), 7), ("no_helmet", pytest.approx(0.4), (5.0, 6.0, 7.0, 8.0), 9)]
    assert yolo.kwargs == {"persist": True, "imgsz": 1280, "conf": 0.25, "quantize": 16,
                           "tracker": "bytetrack.yaml", "verbose": False}
    det.cfg = CFG.model_copy(update={"half": False})
    det.track(None)
    assert "quantize" not in yolo.kwargs


def test_untracked_and_empty_results(tmp_path):
    yolo = FakeYolo(Boxes([[1, 2, 3, 4]], [0.9], [5], None))
    det = YoloDetector(CFG, weights(tmp_path), loader=lambda w: (yolo, "8.4.183"))
    assert det.track(None)[0].track_id is None
    yolo.boxes = Boxes(np.zeros((0, 4)), [], [], None)
    assert det.track(None) == []
    yolo.boxes = None
    assert det.track(None) == []


def test_missing_weights_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="model.detector"):
        YoloDetector(CFG, tmp_path / "nope.pt", loader=lambda w: (None, ""))


def test_wrong_class_order_stops_the_service(tmp_path):
    names = dict(enumerate(["bicycle", "motorcycle", "rider", "helmet", "no_helmet", "plate"]))
    with pytest.raises(ModelContractError, match="6.1"):
        YoloDetector(CFG, weights(tmp_path), loader=lambda w: (FakeYolo(None, names), "8.4.183"))


@pytest.mark.parametrize("change,match", [
    ({"class_names": ["a"]}, "sidecar class_names"),
    ({"imgsz": 960}, "imgsz"),
])
def test_sidecar_mismatches_are_errors(change, match):
    side = {**SIDE, "interface": {**SIDE["interface"], **change}}
    with pytest.raises(ModelContractError, match=match):
        check_contract(list(CLASS_NAMES), CFG, side, "8.4.183")


def test_soft_mismatches_are_warnings(tmp_path, caplog):
    side = {**SIDE, "interface": {**SIDE["interface"], "recommended_conf": {"det_conf": 0.3}}}
    with caplog.at_level(logging.WARNING):
        YoloDetector(CFG, weights(tmp_path, side), loader=lambda w: (FakeYolo(None), "8.4.200"))
    assert "8.4.200 installed" in caplog.text and "recommended 0.3" in caplog.text
    assert check_contract(list(CLASS_NAMES), CFG, None, "x") == [
        "no sidecar .json next to the weights: imgsz and versions not checked"]
    assert ordered_names(["a", "b"]) == ["a", "b"] and ordered_names({1: "b", 0: "a"}) == ["a", "b"]
