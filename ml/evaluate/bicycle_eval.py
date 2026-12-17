"""Bicycle -> motorcycle confusion on the held-out COCO bicycle images (PROJE.md 13.3 step 9).

The images in <work>/bicycle_eval/ contain only parked bicycles nobody rides and no motorcycle, so
every `motorcycle` prediction there is a false one. Per labelled bicycle the outcome is one of
bicycle (found as bicycle), motorcycle_only (overlapped only by a motorcycle box) or missed.

Usage: python ml/evaluate/bicycle_eval.py --config ml/configs/prep_v2.yaml --model models/x.pt --imgsz 1280
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import imread, load_config, read_yolo, require_dir, resolve, run_main, yolo_to_xyxy  # noqa: E402
from detection_metrics import box_iou  # noqa: E402

__version__ = "1.0.0"


def bicycle_outcomes(gt: np.ndarray, pred_box: np.ndarray, pred_cls: np.ndarray, bicycle: int,
                     motorcycle: int, iou_thr: float) -> list[str]:
    """Outcome per GT bicycle box. Boxes are xyxy in the same unit; predictions already filtered by conf."""
    if len(gt) == 0:
        return []
    if len(pred_box) == 0:
        return ["missed"] * len(gt)
    iou = box_iou(gt, pred_box)
    out = []
    for row in iou:
        hit = row >= iou_thr
        if np.any(hit & (pred_cls == bicycle)):
            out.append("bicycle")
        elif np.any(hit & (pred_cls == motorcycle)):
            out.append("motorcycle_only")
        else:
            out.append("missed")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--device", default="0")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    names = cfg["classes"]
    bic, mot = names.index("bicycle"), names.index("motorcycle")
    root = require_dir(resolve(cfg["out_root"]) / "work" / cfg["package"]["name"] / "bicycle_eval", "bicycle_eval")
    paths = sorted((root / "images").glob("*.jpg"))

    from ultralytics import YOLO
    model = YOLO(args.model)
    outcomes, false_motor, images_with_false_motor = Counter(), 0, 0
    for p in paths:
        im = imread(p)
        h, w = im.shape[:2]
        gt = np.array([yolo_to_xyxy(*b[1:]) for b in read_yolo(root / "labels" / f"{p.stem}.txt")]).reshape(-1, 4)
        r = model.predict(im, imgsz=args.imgsz, conf=args.conf, device=args.device, half=True, verbose=False)[0]
        pb, pc = r.boxes.xyxyn.cpu().numpy(), r.boxes.cls.int().cpu().numpy()
        outcomes.update(bicycle_outcomes(gt, pb, pc, bic, mot, args.iou))
        n = int((pc == mot).sum())
        false_motor += n
        images_with_false_motor += n > 0
    n_gt = sum(outcomes.values())
    report = {"script_version": __version__, "model": args.model, "imgsz": args.imgsz, "conf": args.conf,
              "iou": args.iou, "images": len(paths), "bicycles": n_gt,
              "outcomes": {k: {"n": outcomes[k], "rate": round(outcomes[k] / n_gt, 4)}
                           for k in ("bicycle", "motorcycle_only", "missed")},
              "false_motorcycle_boxes": false_motor, "images_with_false_motorcycle": images_with_false_motor}
    Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    run_main(main)
