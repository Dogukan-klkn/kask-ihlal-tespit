"""Draw labels on random images for geometry / pre-label checks (PROJE.md 13.3 step 4).

Usage: python ml/scripts/visualize_samples.py [--config ...] [--n 30] [--split train] [--out DIR]
Default output: <out_root>/work/<package.name>/visualize/
"""
from __future__ import annotations

import argparse
import random

from common import (SPLITS, imread, imwrite_jpg, load_config, read_yolo, require_dir, resolve,
                    run_main, yolo_to_xyxy)

__version__ = "1.0.0"

# BGR colors per class id (motorcycle, bicycle, rider, helmet, no_helmet, plate)
COLORS = [(255, 160, 0), (0, 200, 255), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255)]


def main() -> None:
    import cv2

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--split", choices=SPLITS, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()
    cfg = load_config(args.config)
    names = cfg["classes"]
    work = require_dir(resolve(cfg["out_root"]) / "work" / cfg["package"]["name"], "Work folder")
    out = resolve(args.out) if args.out else work / "visualize"
    n = args.n or int(cfg["package"]["visualize_samples"])
    splits = [args.split] if args.split else list(SPLITS)
    images = sorted(p for s in splits for p in (work / "images" / s).glob("*.jpg"))
    seed = args.seed if args.seed is not None else int(cfg["split"]["seed"])
    for p in random.Random(seed).sample(images, min(n, len(images))):
        img = imread(p)
        h, w = img.shape[:2]
        for c, *b in read_yolo(work / "labels" / p.parent.name / f"{p.stem}.txt"):
            x1, y1, x2, y2 = yolo_to_xyxy(*b)
            p1, p2 = (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h))
            cv2.rectangle(img, p1, p2, COLORS[c % len(COLORS)], 2)
            cv2.putText(img, names[c], (p1[0], max(12, p1[1] - 4)), 0, 0.5, COLORS[c % len(COLORS)], 1)
        imwrite_jpg(out / f"{p.parent.name}_{p.name}", img, 85)
    print(f"Wrote {min(n, len(images))} images to {out}")


if __name__ == "__main__":
    run_main(main)
