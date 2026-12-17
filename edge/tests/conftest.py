"""Shared fixtures: the real camera config and synthetic rear-view detection builders.

Geometry of one synthetic motorcycle (offset x, frame-independent):
  vehicle  (x, 300) - (x+100, 450)
  rider i  (x+10+15i, 180-20i) - (x+90+15i, 400)   covers >= 0.4 of the vehicle box
  head i   centred at (x+50+15i, 200-20i), 30 px, i.e. inside the rider's top half
  plate    (x+30, 420) - (x+70, 440)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.association import Detection, associate
from app.config import EdgeConfig, load_config
from app.rules.base import FrameContext
from app.rules.helmet_rule import HelmetRule
from app.track_state import TrackRegistry

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
ENV = {"CAM01_API_KEY": "test-key-01", "CAM02_API_KEY": "test-key-02"}


@pytest.fixture
def cfg() -> EdgeConfig:
    return load_config(CONFIG_DIR / "cam01.yaml", env=ENV)


def moto(tid: int, x: float = 0.0, heads=(("no_helmet", 0.9),), plate: bool = True,
         cls: str = "motorcycle", riders: bool = True, conf: float = 0.9) -> list[Detection]:
    dets = [Detection(cls, conf, (x, 300.0, x + 100.0, 450.0), tid)]
    for i, (label, hconf) in enumerate(heads):
        if riders:
            dets.append(Detection("rider", 0.85, (x + 10 + 15 * i, 180.0 - 20 * i, x + 90 + 15 * i, 400.0),
                                  100 + 10 * tid + i))
        cx, cy = x + 50 + 15 * i, 200.0 - 20 * i
        dets.append(Detection(label, hconf, (cx - 15, cy - 15, cx + 15, cy + 15)))
    if plate:
        dets.append(Detection("plate", 0.8, (x + 30, 420.0, x + 70, 440.0)))
    return dets


class Pipeline:
    """associate -> track registry -> helmet rule, as the edge main loop will chain them."""

    def __init__(self, cfg: EdgeConfig) -> None:
        self.cfg = cfg
        self.registry = TrackRegistry(cfg.decision.window_seconds, cfg.decision.head_count_conf)
        self.rule = HelmetRule(cfg.decision)
        self.results = []
        self.frame_idx = 0

    def step(self, detections: list[Detection]) -> list:
        ctx = FrameContext(self.frame_idx, self.frame_idx / self.cfg.camera.target_fps, self.cfg.camera.id)
        groups = associate(detections, self.cfg.association)
        out = []
        for state in self.registry.update(ctx.frame_idx, ctx.timestamp, groups):
            res = self.rule.update(state, ctx)
            if res is not None:
                out.append(res)
        self.results.extend(out)
        self.frame_idx += 1
        return out

    def run(self, frames: list[list[Detection]]) -> list:
        for dets in frames:
            self.step(dets)
        return self.results


@pytest.fixture
def pipeline(cfg) -> Pipeline:
    return Pipeline(cfg)
