"""Add COCO images with bicycles that nobody is riding to the work folder (PROJE.md 13.3 step 8).

COCO has no rider/helmet/plate labels, and v1.1 pre-labelling misses most of them
(docs/reports/v2_options.md 4-6). So only images where nothing would be left unlabelled are used:
no motorcycle, no person on a bicycle, and no plate/rider/head found by our own model.
Car plates are not pre-labelled: RideSafe labels plates of motorcycles only, so adding car plates
would contradict the main data.
Two more filters: images whose largest bicycle is too small to see whether it is ridden are dropped
(`min_bicycle_side`), and so are the images listed in `exclude_file` after looking at every image.

Selected images go to images/train as coco_<id>.jpg; `holdout_ratio` of them go to
<work>/bicycle_eval/ and stay out of the package. Run after prelabel.py (it needs bicycle-free labels).

Usage: python ml/scripts/convert_coco_subset.py --config ml/configs/prep_v2.yaml
"""
from __future__ import annotations

import argparse
import csv
import random
import shutil
from collections import Counter
from pathlib import Path

from common import (class_ids, fail, imread, load_config, read_yolo, require_dir, require_file,
                    resolve, run_main, write_json, write_yolo, yolo_to_xyxy)

__version__ = "1.1.0"
COCO_PERSON, COCO_MOTORCYCLE = 0, 3  # original COCO ids of the pretrained model


def is_riding(person, bicycle, overlap_min: float) -> bool:
    """Person box overlaps the bicycle by >= overlap_min of its own area and starts above its middle."""
    iw = min(person[2], bicycle[2]) - max(person[0], bicycle[0])
    ih = min(person[3], bicycle[3]) - max(person[1], bicycle[1])
    area = (person[2] - person[0]) * (person[3] - person[1])
    if iw <= 0 or ih <= 0 or area <= 0:
        return False
    return iw * ih / area >= overlap_min and person[1] < (bicycle[1] + bicycle[3]) / 2


def largest_side(boxes: list, width: int, height: int) -> float:
    """Longest side of the largest box as a share of the longest image side. boxes: (cls, x, y, w, h)."""
    return max((max(w * width, h * height) for _, _, _, w, h in boxes), default=0.0) / max(width, height)


def read_exclusions(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as f:
        return {r["image"]: r["reason"] for r in csv.DictReader(f)}


def drop_reason(bicycles: list, persons: list, has_motorcycle: bool, ours: dict[str, float],
                overlap_min: float, our_conf: dict[str, float]) -> str | None:
    """First reason to drop an image, or None. ours: class -> highest confidence of our model."""
    if not bicycles:
        return "no_bicycle"
    if has_motorcycle:
        return "motorcycle"
    if any(is_riding(p, b, overlap_min) for p in persons for b in bicycles):
        return "person_on_bicycle"
    for name, thr in our_conf.items():
        if ours.get(name, 0.0) >= thr:
            return f"our_model_{name}"
    return None


def predict(model, paths, imgsz, conf, classes, device):
    for i in range(0, len(paths), 4):
        chunk = [imread(p) for p in paths[i:i + 4]]
        for r in model.predict(chunk, imgsz=imgsz, conf=conf, classes=classes, device=device, quantize=16, verbose=False):
            yield list(zip(r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), r.boxes.xyxyn.tolist()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    cc, pl, cls = cfg["coco_bicycle"], cfg["prelabel"], class_ids(cfg)
    src = require_dir(resolve(cfg["raw_root"]) / cc["dir"] / "images" / "val", "COCO subset images")
    work = require_dir(resolve(cfg["out_root"]) / "work" / cfg["package"]["name"], "Work folder")
    report_path = work / "source_coco_bicycle.json"
    if report_path.exists():
        fail(f"{report_path.name} exists: COCO images were already added")
    id_map = {int(k): cls[v] for k, v in cfg["class_maps"]["coco_subset_export"].items()}

    labels = {}
    for p in sorted(src.glob("*.jpg")):
        boxes = read_yolo(src.parents[1] / "labels" / "val" / f"{p.stem}.txt")
        labels[p] = [(id_map[c], *b) for c, *b in boxes]
    cand = [p for p, b in labels.items() if b and all(c == cls["bicycle"] for c, *_ in b)]
    print(f"{len(labels)} images, {len(cand)} with bicycles and no labelled motorcycle")

    from ultralytics import YOLO

    coco = YOLO(str(require_file(resolve(pl["coco_model"]), "COCO model")))
    ours = YOLO(str(require_file(resolve(pl["v1_model"]), "Our model")))
    lo = min(float(cc["person_conf"]), float(cc["motorcycle_conf"]))
    pc = list(predict(coco, cand, cc["person_imgsz"], lo, [COCO_PERSON, COCO_MOTORCYCLE], pl["device"]))
    po = list(predict(ours, cand, pl["imgsz"], min(cc["our_model_conf"].values()), None, pl["device"]))
    excluded = read_exclusions(require_file(resolve(cc["exclude_file"]), "Exclusion list"))
    if unknown := set(excluded) - {p.stem for p in cand}:
        fail(f"{len(unknown)} excluded images are not candidates, e.g. {sorted(unknown)[:3]}")
    reasons, keep = Counter(), []
    for p, a, b in zip(cand, pc, po):
        top: dict[str, float] = {}
        for c, f, _ in b:
            top[cfg["classes"][c]] = max(f, top.get(cfg["classes"][c], 0.0))
        why = drop_reason([yolo_to_xyxy(*x[1:]) for x in labels[p]],
                          [x for c, f, x in a if c == COCO_PERSON and f >= cc["person_conf"]],
                          any(c == COCO_MOTORCYCLE and f >= cc["motorcycle_conf"] for c, f, _ in a),
                          top, float(cc["rider_overlap_min"]), cc["our_model_conf"])
        if why is None:
            h, w = imread(p).shape[:2]
            if largest_side(labels[p], w, h) < float(cc["min_bicycle_side"]):
                why = "too_small"
            elif p.stem in excluded:
                why = f"visual_{excluded[p.stem]}"
        reasons[why or "kept"] += 1
        if why is None:
            keep.append(p)
    rng = random.Random(f"{cfg['split']['seed']}:coco_bicycle")
    hold = set(rng.sample(keep, round(len(keep) * float(cc["holdout_ratio"]))))
    n_boxes = Counter()
    for p in keep:
        img, lab = ((work / "bicycle_eval" / "images", work / "bicycle_eval" / "labels") if p in hold
                    else (work / "images" / "train", work / "labels" / "train"))
        img.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, img / f"coco_{p.stem}.jpg")
        write_yolo(lab / f"coco_{p.stem}.txt", labels[p])
        n_boxes["holdout" if p in hold else "train"] += len(labels[p])
    train = [p for p in keep if p not in hold]
    write_json(report_path, {
        "name": "COCO 2017 subset (bicycles nobody is riding)", "script_version": __version__,
        "license": "annotations CC BY 4.0; images under their Flickr licences",
        "rules": cc, "candidates": len(cand), "decisions": dict(reasons),
        "train_images": len(train), "holdout_images": len(hold), "bicycle_boxes": dict(n_boxes),
        "review": {"status": "pending",
                   "samples": sorted(f"coco_{p.stem}" for p in rng.sample(train, min(int(cc["review_samples"]), len(train))))}})
    print(dict(reasons), f"-> train {len(train)}, holdout {len(hold)}, boxes {dict(n_boxes)}")


if __name__ == "__main__":
    run_main(main)
