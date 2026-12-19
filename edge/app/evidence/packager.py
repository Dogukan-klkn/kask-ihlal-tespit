"""Evidence package: original.jpg, annotated.jpg, plate.jpg, clip.mp4 and manifest.json (8.2-8.3).

The package is assembled under evidence.output_dir/<event_id>/ and only then moved into the
outbox in one rename, so the uploader never sees a half-written package. Each file's SHA-256
is recorded in the manifest; the backend recomputes and compares them (8.4, FR-17).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..config import EvidenceConfig
from ..ocr.consensus import PlateResult
from ..rules.base import RuleResult
from .ring_buffer import BufferedFrame

log = logging.getLogger(__name__)

MANIFEST = "manifest.json"
# File name in the package -> multipart field of POST /ingest/violations (8.4).
FIELDS = {"original.jpg": "original", "annotated.jpg": "annotated", "plate.jpg": "plate", "clip.mp4": "clip"}


class PackageError(Exception):
    """A package could not be written (encoder missing or failing, disk error)."""


@dataclass
class EvidenceInput:
    event_id: str
    camera_id: str
    occurred_at: datetime                # local time with offset
    result: RuleResult
    original: np.ndarray
    annotated: np.ndarray
    plate_crop: np.ndarray | None
    clip_frames: Sequence[BufferedFrame]
    plate: PlateResult
    read_frames: Sequence[int] = ()      # frame index of every OCR read, same order as plate.reads
    model: dict[str, Any] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jpeg(path: Path, image: np.ndarray, quality: int) -> None:
    # imencode + write_bytes: OpenCV's imwrite cannot handle the non-ASCII project path.
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise PackageError(f"JPEG encoding failed for {path.name}")
    path.write_bytes(buf.tobytes())


def clip_fps(frames: Sequence[BufferedFrame], fallback: float) -> float:
    """Average rate of the buffered frames, so the clip plays in real time."""
    if len(frames) >= 2:
        span = frames[-1].timestamp - frames[0].timestamp
        if span > 0:
            return (len(frames) - 1) / span
    return fallback


def encoder_args(encoder: str, cfg: EvidenceConfig) -> list[str]:
    """H.264 settings; clip_crf is the constant quality of either encoder."""
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", str(cfg.clip_crf), "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-threads", str(cfg.clip_threads), "-crf", str(cfg.clip_crf)]


def encode_clip(frames: Sequence[BufferedFrame], path: Path, fps: float, cfg: EvidenceConfig) -> None:
    """H.264 MP4 (yuv420p, +faststart) through ffmpeg; frames of another size are resized."""
    if not frames:
        raise PackageError("no frames for clip.mp4")
    try:
        _run_ffmpeg(frames, path, fps, cfg, cfg.clip_encoder)
    except PackageError as e:
        if cfg.clip_encoder == "libx264":
            raise
        # No NVIDIA encoder, or its sessions / memory are used up: the evidence matters more than the CPU.
        log.warning("%s failed, encoding %s with libx264: %s", cfg.clip_encoder, path.name, e)
        _run_ffmpeg(frames, path, fps, cfg, "libx264")


def _run_ffmpeg(frames: Sequence[BufferedFrame], path: Path, fps: float, cfg: EvidenceConfig, encoder: str) -> None:
    h, w = frames[0].image.shape[:2]
    cmd = [cfg.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps:.3f}", "-i", "-",
           "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", *encoder_args(encoder, cfg),
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        raise PackageError(f"cannot start ffmpeg ({cfg.ffmpeg}): {e}") from e
    try:
        for f in frames:
            img = f.image
            if img.shape[:2] != (h, w):
                img = cv2.resize(img, (w, h))
            proc.stdin.write(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
        proc.stdin.close()
    except OSError:
        pass  # ffmpeg died; its exit code and stderr are reported below
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0 or not path.exists():
        raise PackageError(f"ffmpeg failed: {err.strip()[:500]}")


def build_manifest(inp: EvidenceInput, files: dict[str, str]) -> dict[str, Any]:
    d = inp.result.details
    plate = inp.plate.to_manifest()
    for read, idx in zip(plate["reads"], inp.read_frames):
        read["frame_index"] = idx
    return {
        "event_id": inp.event_id,
        "violation_type": inp.result.violation_type,
        "camera_id": inp.camera_id,
        "occurred_at": inp.occurred_at.isoformat(timespec="milliseconds"),
        "track_id": inp.result.track_id,
        "vehicle_class": d["vehicle_class"],
        "vehicle_class_ratio": d["vehicle_class_ratio"],
        "rider_count": d["rider_count"],
        "violator_count": d["violator_count"],
        "heads": d["heads"],
        "decision": d["decision"],
        "plate": plate,
        "speed_kmh_estimate": None,
        "model": inp.model,
        "files": [{"name": n, "sha256": h} for n, h in files.items()],
    }


ClipEncoder = Callable[[Sequence[BufferedFrame], Path, float, EvidenceConfig], None]


def _move(src: Path, dst: Path, attempts: int = 20, wait: float = 0.25) -> None:
    """os.replace, retried: on Windows a virus scanner may hold a fresh file for a moment (WinError 5)."""
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(wait)


def write_package(inp: EvidenceInput, cfg: EvidenceConfig, work_dir: Path, outbox_dir: Path,
                  fallback_fps: float, encoder: ClipEncoder = encode_clip) -> Path:
    """Write the package and move it into the outbox; returns its outbox directory."""
    tmp = work_dir / inp.event_id
    final = outbox_dir / inp.event_id
    if final.exists():
        raise PackageError(f"package {inp.event_id} already in the outbox")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        write_jpeg(tmp / "original.jpg", inp.original, cfg.jpeg_quality)
        write_jpeg(tmp / "annotated.jpg", inp.annotated, cfg.jpeg_quality)
        if inp.plate_crop is not None and inp.plate_crop.size:
            write_jpeg(tmp / "plate.jpg", inp.plate_crop, cfg.jpeg_quality)
        encoder(inp.clip_frames, tmp / "clip.mp4", clip_fps(inp.clip_frames, fallback_fps), cfg)
        files = {name: sha256_file(tmp / name) for name in FIELDS if (tmp / name).exists()}
        manifest = build_manifest(inp, files)
        (tmp / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        outbox_dir.mkdir(parents=True, exist_ok=True)
        _move(tmp, final)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    log.info("event %s packaged (%s)", inp.event_id, ", ".join(files))
    return final
