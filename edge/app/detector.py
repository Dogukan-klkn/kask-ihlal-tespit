"""YOLO detector + ByteTrack (PROJE.md 6.1-6.2) behind the edge's Detection type.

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
from typing import Any

import numpy as np

from .association import Detection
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


class YoloDetector:
    def __init__(self, cfg: ModelConfig, weights: Path,
                 loader: Callable[[Path], tuple[Any, str]] = _ultralytics) -> None:
        if not weights.is_file():
            raise FileNotFoundError(f"detector weights not found: {weights} (model.detector in the camera config)")
        self.cfg = cfg
        self.model, version = loader(weights)
        self.names = ordered_names(self.model.names)
        for w in check_contract(self.names, cfg, load_sidecar(weights), version):
            log.warning("detector: %s", w)
        log.info("detector %s loaded (imgsz %d, conf %.2f, tracker %s)", weights.name, cfg.imgsz,
                 cfg.det_conf, cfg.tracker)

    def track(self, image: np.ndarray) -> list[Detection]:
        # model.half -> quantize=16: Ultralytics 8.4.183 deprecates `half` and maps it to the same
        # FP16 inference (ML note 2026-12-12).
        precision = {"quantize": 16} if self.cfg.half else {}
        res = self.model.track(image, persist=True, imgsz=self.cfg.imgsz, conf=self.cfg.det_conf,
                               tracker=self.cfg.tracker, verbose=False, **precision)[0]
        b = res.boxes
        if b is None or len(b) == 0:
            return []
        xyxy = b.xyxy.cpu().numpy().tolist()
        conf = b.conf.cpu().numpy().tolist()
        cls = b.cls.cpu().numpy().astype(int).tolist()
        ids = b.id.cpu().numpy().astype(int).tolist() if b.id is not None else [None] * len(cls)
        return [Detection(self.names[c], float(s), tuple(float(v) for v in box), tid)
                for box, s, c, tid in zip(xyxy, conf, cls, ids)]
