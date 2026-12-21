"""Edge camera configuration (PROJE.md 18.1).

Every threshold and duration used by the edge service lives here; logic modules receive
the relevant section and never hard-code values (NFR-09).
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated, Any, Literal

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
    # Capture resilience (NFR-06): reconnect with doubling delay; no frame for stall_seconds = lost.
    reconnect_initial_seconds: float = Field(gt=0)
    reconnect_max_seconds: float = Field(gt=0)
    stall_seconds: float = Field(gt=0)

    @model_validator(mode="after")
    def _reconnect_bounds(self) -> "CameraConfig":
        if self.reconnect_initial_seconds > self.reconnect_max_seconds:
            raise ValueError("reconnect_initial_seconds must not exceed reconnect_max_seconds")
        return self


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
    # Decision window in seconds (PROJE.md 6.5, decision 57): the frames in which the track was
    # seen during the last window_seconds; independent of the frame rate.
    window_seconds: float = Field(gt=0)
    min_positive_ratio: float = Ratio
    min_frames: int = Field(gt=0)
    # None means "same as model.det_conf" (PROJE.md 6.5); filled in by EdgeConfig.
    head_count_conf: float | None = Field(default=None, ge=0.0, le=1.0)
    no_helmet_mean_conf_min: float = Conf
    # Above 0.5 so that motorcycle and bicycle can never both win the vote.
    vehicle_class_ratio: float = Field(gt=0.5, le=1.0)
    # Person counts (decision 93): head boxes overlapping by IoU >= this are one head (counting only).
    head_merge_iou: float = Ratio
    # Repeat suppression (decision 92, app/repeats.py).
    repeat_gap_seconds: float = Field(ge=0)
    repeat_distance: float = Field(ge=0)      # centre distance / mean vehicle box height
    repeat_size_ratio: float = Ratio          # smaller / larger vehicle box height
    repeat_same_iou: float = Ratio            # same-frame boxes below this IoU are two vehicles


class EnhanceConfig(_Section):
    """Crop enhancement before OCR (PROJE.md 7.3, decision 72)."""
    min_width: int = Field(gt=0)        # narrower crops are upscaled (cubic) to this width
    clahe_clip: float = Field(gt=0)
    clahe_tile: int = Field(gt=0)       # CLAHE tile grid is clahe_tile x clahe_tile
    sharpen: float = Field(ge=0)        # unsharp-mask amount; 0 disables sharpening
    sharpen_sigma: float = Field(gt=0)  # Gaussian sigma of the unsharp mask


class OcrConfig(_Section):
    plate_format: Literal["TR", "IN"] = "TR"  # plate rules of the camera's country (decision 96)
    device: str = Field(min_length=1)
    det_model: str = Field(min_length=1)
    rec_model: str = Field(min_length=1)
    rec_model_dir: str | None = None    # exported fine-tuned recognition model (decision 75); None = stock model
    model_cache_dir: str = Field(min_length=1)  # PaddleOCR model downloads (opened via an ASCII short path)
    enable_mkldnn: bool                 # False: paddlepaddle 3.3.1 + oneDNN fails on PP-OCRv6 (ML note)
    cpu_threads: int = Field(gt=0)      # CPU inference threads; OCR must not starve the detection loop (7.7)
    # lines: two fixed bands read by the recognition model only (decision 72);
    # joint: detection + recognition on the whole crop, then line merge (7.4).
    read_mode: Literal["lines", "joint"]
    line_bands: list[tuple[float, float]] = Field(min_length=2, max_length=2)  # [top, bottom] height shares
    # Left share of the crop cut from the upper line before OCR, per plate format (decision 97).
    country_strip: dict[Literal["TR", "IN"], Annotated[float, Field(ge=0, lt=0.5)]] = Field(default_factory=dict)
    line_overlap_min: float = Ratio     # joint mode: vertical overlap / smaller box height (decision 70)
    enhance: EnhanceConfig
    best_n_crops: int = Field(gt=0)
    consensus_conf_min: float = Conf
    char_conf_min: float = Conf
    min_agreeing_reads: int = Field(gt=0)  # reads whose own text equals the consensus (decision 73)

    @model_validator(mode="after")
    def _bands_are_ordered(self) -> "OcrConfig":
        for top, bottom in self.line_bands:
            if not 0.0 <= top < bottom <= 1.0:
                raise ValueError(f"line band [{top}, {bottom}] must satisfy 0 <= top < bottom <= 1")
        if self.line_bands[0][0] > self.line_bands[1][0]:
            raise ValueError("line_bands must list the upper line first")
        return self


class EvidenceConfig(_Section):
    buffer_seconds: float = Field(gt=0)
    post_event_seconds: float = Field(ge=0)
    output_dir: str = Field(min_length=1)
    outbox_dir: str = Field(min_length=1)
    rejected_dir: str = Field(min_length=1)   # packages the backend refused (4xx), kept for inspection
    jpeg_quality: int = Field(ge=1, le=100)
    ffmpeg: str = Field(min_length=1)         # executable used to encode clip.mp4 (H.264)
    clip_crf: int = Field(ge=0, le=51)
    # h264_nvenc: NVIDIA encoder, ~8-10x less CPU per clip; falls back to libx264 when it fails.
    clip_encoder: Literal["h264_nvenc", "libx264"]
    clip_threads: int = Field(gt=0)           # libx264 threads; must leave CPU for the detection loop


class UploaderConfig(_Section):
    timeout_seconds: float = Field(gt=0)
    poll_seconds: float = Field(gt=0)          # outbox scan interval
    retry_initial_seconds: float = Field(gt=0)
    retry_max_seconds: float = Field(gt=0)

    @model_validator(mode="after")
    def _retry_bounds(self) -> "UploaderConfig":
        if self.retry_initial_seconds > self.retry_max_seconds:
            raise ValueError("retry_initial_seconds must not exceed retry_max_seconds")
        return self


class RuntimeConfig(_Section):
    track_lost_seconds: float = Field(gt=0)    # a track unseen this long is closed (counts, crop memory)
    heartbeat_seconds: float = Field(gt=0)     # must stay below the backend's CAMERA_OFFLINE_AFTER_SECONDS
    fps_log_seconds: float = Field(gt=0)       # processing FPS / decision window report interval
    state_dir: str = Field(min_length=1)       # small JSON state (hourly counts) kept across restarts
    measure_dir: str | None = None             # JSON Lines measurement log for F9 runs; null = off


class StreamConfig(_Section):
    enabled: bool
    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)
    width: int = Field(gt=0)
    fps: float = Field(gt=0)
    jpeg_quality: int = Field(ge=1, le=100)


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
    uploader: UploaderConfig
    runtime: RuntimeConfig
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
