"""Shared helpers for the data preparation scripts."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "ml" / "configs" / "prep.yaml"
SPLITS = ("train", "val", "test")


class PrepError(RuntimeError):
    """Raised for user-facing errors (missing files, bad config)."""


def fail(msg: str) -> None:
    raise PrepError(msg)


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path) if path else DEFAULT_CONFIG
    if not path.is_file():
        fail(f"Config file not found: {path}")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve(p: str | Path) -> Path:
    """Resolve a config path relative to the repo root."""
    p = Path(p)
    return p if p.is_absolute() else REPO_ROOT / p


def require_file(p: Path, what: str) -> Path:
    if not p.is_file():
        fail(f"{what} not found: {p}")
    return p


def require_dir(p: Path, what: str) -> Path:
    if not p.is_dir():
        fail(f"{what} not found: {p}")
    return p


def class_ids(cfg: dict) -> dict[str, int]:
    return {name: i for i, name in enumerate(cfg["classes"])}


# ---------------------------------------------------------------- image io
# cv2.imread/imwrite fail on non-ASCII Windows paths (the repo path contains "ü"),
# so images go through numpy buffers.
def imread(path: Path):
    import cv2
    import numpy as np

    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        fail(f"Could not decode image: {path}")
    return img


def imwrite_jpg(path: Path, img, quality: int) -> None:
    import cv2

    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        fail(f"Could not encode image: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    buf.tofile(str(path))


def open_video(path: Path):
    """cv2.VideoCapture for a file inside the repo.

    VideoCapture cannot open non-ASCII absolute paths on Windows, so the file is opened through
    its path relative to the current directory (run scripts from the repo root). This keeps
    temporary video files inside the project instead of the system temp folder.
    """
    import os

    import cv2

    rel = os.path.relpath(path)
    if not rel.isascii():
        fail(f"Video path relative to the current directory is not ASCII ({rel}); "
             "run the script from the repo root")
    cap = cv2.VideoCapture(rel)
    if not cap.isOpened():
        fail(f"Could not open video {path}")
    return cap


# ---------------------------------------------------------------- YOLO labels
Box = tuple[int, float, float, float, float]  # cls, cx, cy, w, h (normalized)


def read_yolo(path: Path) -> list[Box]:
    if not path.is_file():
        return []
    out: list[Box] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 5:
            out.append((int(parts[0]), *map(float, parts[1:])))
    return out


def format_yolo(box: Box) -> str:
    c, x, y, w, h = box
    return f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}"


def write_yolo(path: Path, boxes: Iterable[Box]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [format_yolo(b) for b in boxes]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def xyxy_to_yolo(b: list[float], w: int, h: int) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = b
    return ((x1 + x2) / 2 / w, (y1 + y2) / 2 / h, (x2 - x1) / w, (y2 - y1) / h)


def yolo_to_xyxy(cx: float, cy: float, bw: float, bh: float) -> tuple[float, float, float, float]:
    return (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)


def iou(a, b) -> float:
    """IoU of two xyxy boxes (any consistent unit)."""
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


# ---------------------------------------------------------------- misc
def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except Exception:
        return None


def run_main(main) -> None:
    """Run a CLI entry point and turn PrepError into a clean exit message."""
    try:
        main()
    except PrepError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)
