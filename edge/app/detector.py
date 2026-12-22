"""YOLO detector + ByteTrack (PROJE.md 6.1-6.2) behind the edge's Detection type.

Only vehicles are tracked (decision 88): ByteTrack gets motorcycle and bicycle boxes; riders,
heads and plates come straight from the detector in every frame. Ultralytics' own track mode
drops every detection without a confirmed track, which lost most small, fast-moving heads.

Before the first frame the model is checked against the interface contract (CLAUDE.md):
the class names and their order must be motorcycle, bicycle, rider, helmet, no_helmet,
plate (6.1); the sidecar <model>.json (when present) must agree on classes, imgsz and the
Ultralytics version. A mismatch stops the service with a clear message.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .association import VEHICLE_CLASSES, Detection
from .config import ModelConfig

log = logging.getLogger(__name__)

CLASS_NAMES = ("motorcycle", "bicycle", "rider", "helmet", "no_helmet", "plate")


class ModelContractError(Exception):
    """The weights do not match the interface contract or the camera config."""


def ordered_names(names: dict[int, str] | list[str]) -> list[str]:
    if isinstance(names, dict):
        return [names[i] for i in sorted(names)]
    return list(names)


def check_contract(names: list[str], cfg: ModelConfig, sidecar: dict[str, Any] | None,
                   ultralytics_version: str) -> list[str]:
    """Raise on a hard mismatch; return warnings for soft ones."""
    if tuple(names) != CLASS_NAMES:
        raise ModelContractError(f"model classes {names} differ from the contract {list(CLASS_NAMES)} (PROJE.md 6.1)")
    warnings: list[str] = []
    if sidecar is None:
        warnings.append("no sidecar .json next to the weights: imgsz and versions not checked")
        return warnings
    iface = sidecar.get("interface", {})
    if iface.get("class_names") and tuple(iface["class_names"]) != CLASS_NAMES:
        raise ModelContractError(f"sidecar class_names {iface['class_names']} differ from the contract")
    if iface.get("imgsz") is not None and int(iface["imgsz"]) != cfg.imgsz:
        raise ModelContractError(f"model.imgsz {cfg.imgsz} differs from the model's imgsz {iface['imgsz']}")
    want = iface.get("ultralytics_version") or sidecar.get("ultralytics_version")
    if want and want != ultralytics_version:
        warnings.append(f"ultralytics {ultralytics_version} installed, model built with {want}")
    rec = (iface.get("recommended_conf") or {}).get("det_conf")
    if rec is not None and float(rec) != cfg.det_conf:
        warnings.append(f"model.det_conf {cfg.det_conf} differs from the recommended {rec}")
    return warnings


def load_sidecar(weights: Path) -> dict[str, Any] | None:
    path = weights.with_suffix(".json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _ultralytics(weights: Path) -> tuple[Any, str]:  # pragma: no cover - needs torch/ultralytics
    import ultralytics
    from ultralytics import YOLO

    return YOLO(str(weights)), ultralytics.__version__


class VehicleTracker(Protocol):
    def update(self, rows: np.ndarray, image_hw: tuple[int, int]) -> dict[int, int]:
        """rows: N x 6 (x1, y1, x2, y2, conf, class) -> {row index: track id}; rows without a track are absent."""


class ByteTracker:
    """Ultralytics' ByteTrack, fed with boxes instead of running inside model.track."""

    def __init__(self, tracker_yaml: str) -> None:
        from ultralytics.engine.results import Boxes
        from ultralytics.trackers.byte_tracker import BYTETracker
        from ultralytics.utils import YAML, IterableSimpleNamespace
        from ultralytics.utils.checks import check_yaml

        self._boxes = Boxes
        self._tracker = BYTETracker(IterableSimpleNamespace(**YAML.load(check_yaml(tracker_yaml))))

    def update(self, rows: np.ndarray, image_hw: tuple[int, int]) -> dict[int, int]:
        # Output columns: x1, y1, x2, y2, track id, score, class, input row index.
        out = self._tracker.update(self._boxes(rows, image_hw))
        return {int(r[7]): int(r[4]) for r in out}


class YoloDetector:
    def __init__(self, cfg: ModelConfig, weights: Path,
                 loader: Callable[[Path], tuple[Any, str]] = _ultralytics,
                 tracker: Callable[[str], VehicleTracker] = ByteTracker) -> None:
        if not weights.is_file():
            raise FileNotFoundError(f"detector weights not found: {weights} (model.detector in the camera config)")
        self.cfg = cfg
        self.model, version = loader(weights)
        self.names = ordered_names(self.model.names)
        self._make_tracker = tracker
        self.tracker = tracker(cfg.tracker)
        for w in check_contract(self.names, cfg, load_sidecar(weights), version):
            log.warning("detector: %s", w)
        log.info("detector %s loaded (imgsz %d, conf %.2f, tracker %s)", weights.name, cfg.imgsz,
                 cfg.det_conf, cfg.tracker)

    def reset(self) -> None:
        """Forget every track (a new demo run starts the video from the beginning, decision 100)."""
        self.tracker = self._make_tracker(self.cfg.tracker)

    def track(self, image: np.ndarray) -> list[Detection]:
        """Detections of one frame with the detector's own boxes; only vehicles carry a track id.

        A vehicle whose track is not confirmed yet has track_id None (association skips it).
        """
        # model.half -> quantize=16: Ultralytics 8.4.183 deprecates `half` and maps it to the same
        # FP16 inference (ML note 2026-12-12).
        precision = {"quantize": 16} if self.cfg.half else {}
        res = self.model.predict(image, imgsz=self.cfg.imgsz, conf=self.cfg.det_conf, verbose=False, **precision)[0]
        b = res.boxes
        rows = np.zeros((0, 6), np.float32)
        if b is not None and len(b) > 0:
            rows = np.column_stack([b.xyxy.cpu().numpy(), b.conf.cpu().numpy(), b.cls.cpu().numpy()]).astype(np.float32)
        names = [self.names[int(r[5])] for r in rows]
        # The tracker also runs on frames without vehicles, so that lost tracks age and expire.
        fed = [i for i, n in enumerate(names) if n in VEHICLE_CLASSES]
        ids = {fed[k]: tid for k, tid in self.tracker.update(rows[fed], image.shape[:2]).items()}
        return [Detection(n, float(r[4]), tuple(float(v) for v in r[:4]), ids.get(i))
                for i, (n, r) in enumerate(zip(names, rows))]
