"""Detector wrapper: interface contract checks and conversion of tracker output to Detection."""
import json
import logging

import numpy as np
import pytest

from app.association import associate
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
    def __init__(self, xyxy, conf, cls):
        self.xyxy, self.conf, self.cls = T(xyxy), T(conf), T(cls)

    def __len__(self):
        return len(self.conf.v)


class FakeYolo:
    def __init__(self, boxes, names=None):
        self.names = names or dict(enumerate(CLASS_NAMES))
        self.boxes = boxes
        self.kwargs = None

    def predict(self, image, **kw):
        self.kwargs = kw
        return [type("R", (), {"boxes": self.boxes})()]


class FakeTracker:
    """Gives ids 7, 8, ... to the rows it gets; `skip` rows stay without a track."""

    def __init__(self, skip=()):
        self.calls, self.skip = [], skip

    def update(self, rows, image_hw):
        self.calls.append((rows.copy(), image_hw))
        return {i: 7 + i for i in range(len(rows)) if i not in self.skip}


IMG = np.zeros((10, 20, 3), np.uint8)


def detector(tmp_path, yolo, tracker=None, version="8.4.183", sidecar=SIDE):
    return YoloDetector(CFG, weights(tmp_path, sidecar), loader=lambda w: (yolo, version),
                        tracker=lambda yaml: tracker or FakeTracker())


def weights(tmp_path, sidecar=SIDE):
    w = tmp_path / "m.pt"
    w.write_bytes(b"x")
    if sidecar is not None:
        w.with_suffix(".json").write_text(json.dumps(sidecar), encoding="utf-8")
    return w


def test_only_vehicles_are_tracked_and_every_detection_is_kept(tmp_path):
    """Decision 88: heads, riders and plates bypass the tracker; boxes are the detector's own."""
    boxes = [[5, 6, 7, 8], [1, 2, 3, 4], [1, 0, 3, 3], [2, 3, 3, 4], [6, 6, 9, 9], [4, 4, 5, 5]]
    yolo = FakeYolo(Boxes(boxes, [0.4, 0.9, 0.8, 0.7, 0.6, 0.5], [4, 0, 2, 5, 1, 3]))
    trk = FakeTracker(skip=(1,))  # the bicycle has no confirmed track yet
    det = detector(tmp_path, yolo, trk)
    out = det.track(IMG)
    assert [(d.cls, d.track_id) for d in out] == [("no_helmet", None), ("motorcycle", 7), ("rider", None),
                                                  ("plate", None), ("bicycle", None), ("helmet", None)]
    assert [d.box for d in out] == [tuple(map(float, b)) for b in boxes]
    assert out[0].conf == pytest.approx(0.4)
    rows, hw = trk.calls[0]
    assert rows[:, 5].tolist() == [0, 1] and hw == (10, 20)
    assert yolo.kwargs == {"imgsz": 1280, "conf": 0.25, "quantize": 16, "verbose": False}
    det.cfg = CFG.model_copy(update={"half": False})
    det.track(IMG)
    assert "quantize" not in yolo.kwargs


def test_tracker_also_sees_frames_without_vehicles(tmp_path):
    trk = FakeTracker()
    yolo = FakeYolo(Boxes([[1, 2, 3, 4]], [0.9], [5]))
    det = detector(tmp_path, yolo, trk)
    assert det.track(IMG)[0].track_id is None
    for empty in (Boxes(np.zeros((0, 4)), [], []), None):
        yolo.boxes = empty
        assert det.track(IMG) == []
    assert [rows.shape for rows, _ in trk.calls] == [(0, 6)] * 3


def test_fast_small_head_reaches_the_association(tmp_path, cfg):
    """With the real ByteTrack: a head moving more than its own width per frame is never lost."""
    pytest.importorskip("ultralytics")
    yolo = FakeYolo(None)
    det = YoloDetector(CFG, weights(tmp_path), loader=lambda w: (yolo, "8.4.183"))
    ids, heads = set(), 0
    for i in range(8):
        dx = 30 * i
        yolo.boxes = Boxes([[100 + dx, 200, 250 + dx, 400], [160 + dx, 100, 180 + dx, 120]], [0.9, 0.8], [0, 4])
        groups = associate(det.track(np.zeros((480, 640, 3), np.uint8)), cfg.association)
        ids |= set(groups)
        heads += sum(len(g.heads) for g in groups.values())
        for g in groups.values():
            assert g.vehicle.box == (100.0 + dx, 200.0, 250.0 + dx, 400.0)  # not the Kalman estimate
    assert len(ids) == 1 and heads >= 7


def test_missing_weights_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="model.detector"):
        YoloDetector(CFG, tmp_path / "nope.pt", loader=lambda w: (None, ""))


def test_wrong_class_order_stops_the_service(tmp_path):
    names = dict(enumerate(["bicycle", "motorcycle", "rider", "helmet", "no_helmet", "plate"]))
    with pytest.raises(ModelContractError, match="6.1"):
        detector(tmp_path, FakeYolo(None, names))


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
        detector(tmp_path, FakeYolo(None), version="8.4.200", sidecar=side)
    assert "8.4.200 installed" in caplog.text and "recommended 0.3" in caplog.text
    assert check_contract(list(CLASS_NAMES), CFG, None, "x") == [
        "no sidecar .json next to the weights: imgsz and versions not checked"]
    assert ordered_names(["a", "b"]) == ["a", "b"] and ordered_names({1: "b", 0: "a"}) == ["a", "b"]
