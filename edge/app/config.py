"""Edge camera configuration (PROJE.md 18.1).

Every threshold and duration used by the edge service lives here; logic modules receive
the relevant section and never hard-code values (NFR-09).
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

Ratio = Field(gt=0.0, le=1.0)
Conf = Field(ge=0.0, le=1.0)


class ConfigError(Exception):
    """Raised for a missing, unreadable or invalid configuration file."""


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CameraConfig(_Section):
    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    backend_url: str = Field(min_length=1)
    api_key: str = Field(min_length=1)
    target_fps: float = Field(gt=0)


class ModelConfig(_Section):
    detector: str = Field(min_length=1)
    imgsz: int = Field(gt=0)
    half: bool
    det_conf: float = Conf
    tracker: str = Field(min_length=1)


class AssociationConfig(_Section):
    rider_motor_overlap_min: float = Ratio
    head_up_expand_ratio: float = Field(ge=0.0)
    head_rider_top_ratio: float = Ratio


class DecisionConfig(_Section):
    window_frames: int = Field(gt=0)
    min_positive_frames: int = Field(gt=0)
    # None means "same as model.det_conf" (PROJE.md 6.5); filled in by EdgeConfig.
    head_count_conf: float | None = Field(default=None, ge=0.0, le=1.0)
    no_helmet_mean_conf_min: float = Conf
    # Above 0.5 so that motorcycle and bicycle can never both win the vote.
    vehicle_class_ratio: float = Field(gt=0.5, le=1.0)

    @model_validator(mode="after")
    def _k_within_window(self) -> "DecisionConfig":
        if self.min_positive_frames > self.window_frames:
            raise ValueError(
                f"min_positive_frames ({self.min_positive_frames}) must not exceed "
                f"window_frames ({self.window_frames})")
        return self


class OcrConfig(_Section):
    device: str = Field(min_length=1)
    det_model: str = Field(min_length=1)
    rec_model: str = Field(min_length=1)
    best_n_crops: int = Field(gt=0)
    consensus_conf_min: float = Conf
    char_conf_min: float = Conf


class EvidenceConfig(_Section):
    buffer_seconds: float = Field(gt=0)
    post_event_seconds: float = Field(ge=0)
    output_dir: str = Field(min_length=1)
    outbox_dir: str = Field(min_length=1)


class StreamConfig(_Section):
    enabled: bool
    port: int = Field(gt=0, lt=65536)
    width: int = Field(gt=0)
    fps: float = Field(gt=0)


class SpeedConfig(_Section):
    enabled: bool = False
    image_points: list[list[float]] = Field(default_factory=list)
    world_points_m: list[list[float]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _four_points_when_enabled(self) -> "SpeedConfig":
        if self.enabled:
            for name in ("image_points", "world_points_m"):
                pts = getattr(self, name)
                if len(pts) != 4 or any(len(p) != 2 for p in pts):
                    raise ValueError(f"{name} must hold 4 [x, y] points when speed_estimation is enabled")
        return self


class EdgeConfig(_Section):
    camera: CameraConfig
    model: ModelConfig
    association: AssociationConfig
    decision: DecisionConfig
    ocr: OcrConfig
    evidence: EvidenceConfig
    stream: StreamConfig
    speed_estimation: SpeedConfig = Field(default_factory=SpeedConfig)

    @model_validator(mode="after")
    def _default_head_count_conf(self) -> "EdgeConfig":
        if self.decision.head_count_conf is None:
            self.decision.head_count_conf = self.model.det_conf
        return self


def expand_env(value: Any, env: dict[str, str] | None = None) -> Any:
    """Replace ${VAR} in every string of a parsed YAML tree. Unset variables are an error."""
    env = os.environ if env is None else env
    if isinstance(value, dict):
        return {k: expand_env(v, env) for k, v in value.items()}
    if isinstance(value, list):
        return [expand_env(v, env) for v in value]
    if isinstance(value, str):
        missing = [name for name in _ENV_RE.findall(value) if name not in env]
        if missing:
            raise ConfigError(f"environment variable(s) not set: {', '.join(sorted(set(missing)))}")
        return _ENV_RE.sub(lambda m: env[m.group(1)], value)
    return value


def parse_config(data: Any, env: dict[str, str] | None = None) -> EdgeConfig:
    if not isinstance(data, dict):
        raise ConfigError("configuration root must be a mapping")
    try:
        return EdgeConfig.model_validate(expand_env(data, env))
    except ValidationError as exc:
        raise ConfigError(f"invalid configuration:\n{exc}") from exc


def load_config(path: str | Path, env: dict[str, str] | None = None) -> EdgeConfig:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"cannot parse {path}: {exc}") from exc
    return parse_config(data, env)
