"""Pre-label MISSING classes with a detector, never touching existing labels (PROJE.md 13.3).

Rules (13.3 note):
 1. Only classes listed in the job's `add_classes` are added, and only if the source has none of them.
 2. A prediction is dropped if IoU > iou_dedup with an existing box of any class in
    `suppress_against[<class>]` (e.g. bicycle vs. existing bicycle/motorcycle), or if at least
    `contain_against[<class>][<existing class>]` of its area lies inside such a box.
    A job may override the global `conf_min` (13.3 rule 4: raise it when the error rate is high).
 3. `review_samples` images with added boxes are drawn for visual review; the result is recorded
    with the `review` sub-command and ends up in the package manifest.
Existing label lines are never rewritten: new lines are appended.

The model's class ids are translated with the job's `class_map` (e.g. coco_pretrained_model:
1=bicycle, 3=motorcycle). This map is NOT the coco_subset export map (0=bicycle, 1=motorcycle).

Usage:
  python ml/scripts/prelabel.py run --job ridesafe_bicycle [--config ...] [--limit N]
  python ml/scripts/prelabel.py review --job ridesafe_bicycle --checked 50 --wrong 2 --notes "..."
  python ml/scripts/prelabel.py undo --job ridesafe_bicycle
"""
from __future__ import annotations

import argparse
import datetime as dt
import random
from pathlib import Path

from common import (SPLITS, Box, class_ids, fail, format_yolo, imread, imwrite_jpg, iou,
                    load_config, read_json, read_yolo, require_dir, require_file, resolve,
                    run_main, write_json, yolo_to_xyxy)

__version__ = "1.0.0"

Pred = tuple[int, float, tuple[float, float, float, float]]  # target cls id, conf, xyxy (normalized)


def model_to_target_ids(class_map: dict, add_classes: list[str], cls: dict[str, int]) -> dict[int, int]:
    """model class id -> target class id, restricted to the classes this job may add."""
    for name in add_classes:
        if name not in cls:
            fail(f"Unknown target class in add_classes: {name}")
    out = {int(mid): cls[name] for mid, name in class_map.items() if name in add_classes}
    missing = set(add_classes) - {n for n in class_map.values()}
    if missing:
        fail(f"class_map has no model id for: {sorted(missing)}")
    return out


def map_predictions(raw: list[tuple[int, float, tuple]], id_map: dict[int, int], conf_min: float) -> list[Pred]:
    return [(id_map[m], c, tuple(b)) for m, c, b in raw if m in id_map and c >= conf_min]


def containment(inner, outer) -> float:
    """Fraction of `inner`'s area that lies inside `outer` (xyxy)."""
    iw = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    ih = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return iw * ih / area if area > 0 else 0.0


def merge(existing: list[Box], preds: list[Pred], suppress_against: dict[int, set[int]],
          iou_dedup: float, contain_against: dict[int, dict[int, float]] | None = None) -> list[Box]:
    """Return the boxes to ADD (existing boxes are never modified).

    contain_against[c][e] = f: drop a class-c prediction if >= f of its area lies inside an
    existing class-e box (e.g. a "bicycle" that is really the lower part of a labelled motorcycle).
    """
    ex = [(c, yolo_to_xyxy(*b)) for c, *b in existing]
    contain_against = contain_against or {}
    added: list[Box] = []
    kept: list[tuple[int, tuple]] = []
    for c, conf, xyxy in sorted(preds, key=lambda p: -p[1]):
        blockers = suppress_against.get(c, {c})
        if any(ec in blockers and iou(xyxy, eb) > iou_dedup for ec, eb in ex):
            continue
        limits = contain_against.get(c, {})
        if any(ec in limits and containment(xyxy, eb) >= limits[ec] for ec, eb in ex):
            continue
        if any(kc == c and iou(xyxy, kb) > iou_dedup for kc, kb in kept):
            continue  # duplicate prediction
        kept.append((c, xyxy))
        x1, y1, x2, y2 = xyxy
        added.append((c, (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1))
    return added


def append_labels(path: Path, boxes: list[Box]) -> None:
    """Append new lines without rewriting the existing ones."""
    if not boxes:
        return
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    prefix = "" if text == "" or text.endswith("\n") else "\n"
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(prefix + "\n".join(format_yolo(b) for b in boxes) + "\n")


def remove_appended(path: Path, n: int, allowed: set[int]) -> None:
    """Undo `append_labels`: drop the last n lines after checking they are pre-label classes."""
    lines = path.read_text(encoding="utf-8").splitlines()
    tail = lines[len(lines) - n:] if n else []
    if n > len(lines) or any(int(l.split()[0]) not in allowed for l in tail):
        fail(f"{path.name}: last {n} lines are not pre-label boxes; refusing to undo")
    keep = lines[: len(lines) - n]
    path.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8", newline="\n")


def cmd_undo(cfg: dict, job_name: str) -> None:
    import shutil

    work, report_path, review_dir = job_paths(cfg, job_name)
    report = read_json(require_file(report_path, f"Prelabel report of {job_name}"))
    cls = class_ids(cfg)
    allowed = {cls[n] for n in report["add_classes"]}
    for key, n in report["added"].items():
        split, stem = key.split("/")
        remove_appended(work / "labels" / split / f"{stem}.txt", n, allowed)
    report_path.unlink()
    shutil.rmtree(review_dir, ignore_errors=True)
    print(f"Removed {sum(report['added'].values())} pre-label boxes from {len(report['added'])} files.")


def draw_review(img_path: Path, existing: list[Box], added: list[Box], names: list[str], out: Path) -> None:
    import cv2

    img = imread(img_path)
    h, w = img.shape[:2]
    for boxes, color, th in ((existing, (160, 160, 160), 1), (added, (0, 0, 255), 3)):
        for c, *b in boxes:
            x1, y1, x2, y2 = yolo_to_xyxy(*b)
            p1, p2 = (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h))
            cv2.rectangle(img, p1, p2, color, th)
            cv2.putText(img, names[c], (p1[0], max(12, p1[1] - 4)), 0, 0.5, color, 1)
    imwrite_jpg(out, img, 85)


def job_paths(cfg: dict, job: str) -> tuple[Path, Path, Path]:
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]
    return work, work / f"prelabel_{job}.json", work / "prelabel_review" / job


def cmd_run(cfg: dict, job_name: str, limit: int | None, force: bool) -> None:
    pl = cfg["prelabel"]
    if job_name not in pl["jobs"]:
        fail(f"Unknown prelabel job: {job_name}")
    job = pl["jobs"][job_name]
    cls = class_ids(cfg)
    names = cfg["classes"]
    work, report_path, review_dir = job_paths(cfg, job_name)
    require_dir(work / "images", "Work image folder (run extract_frames.py first)")
    if report_path.exists() and not force:
        fail(f"{report_path.name} exists: job already ran. Re-running is refused to keep the label audit "
             "trail simple (use --force only on a fresh work folder).")
    model_path = require_file(resolve(pl[job["model"]]), f"Prelabel model '{job['model']}'")
    id_map = model_to_target_ids(cfg["class_maps"][job["class_map"]], job["add_classes"], cls)
    add_ids = {cls[n] for n in job["add_classes"]}
    suppress = {cls[k]: {cls[x] for x in v} for k, v in job.get("suppress_against", {}).items()}
    contain = {cls[k]: {cls[e]: float(f) for e, f in v.items()}
               for k, v in job.get("contain_against", {}).items()}
    conf_min = float(job.get("conf_min", pl["conf_min"]))  # per-job override (13.3 rule 4)

    images = sorted(p for s in SPLITS for p in (work / "images" / s).glob("*.jpg"))
    if limit:
        images = images[:limit]
    # Rule 1: the classes must really be missing in the source.
    for p in images:
        lab = work / "labels" / p.parent.name / f"{p.stem}.txt"
        if any(c in add_ids for c, *_ in read_yolo(lab)):
            fail(f"{lab.name} already contains {job['add_classes']}: the class is not missing in this source")

    from ultralytics import YOLO  # heavy import only when actually running

    model = YOLO(str(model_path))
    per_image: dict[str, int] = {}
    added_total = 0
    dropped = 0
    batch = 8
    for i in range(0, len(images), batch):
        chunk = images[i:i + batch]
        arrays = [imread(p) for p in chunk]
        results = model.predict(arrays, imgsz=pl["imgsz"], conf=conf_min,
                                device=pl["device"], classes=sorted(id_map), verbose=False)
        for p, r in zip(chunk, results):
            raw = [(int(c), float(s), tuple(map(float, b)))
                   for c, s, b in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxyn.tolist())]
            preds = map_predictions(raw, id_map, conf_min)
            lab = work / "labels" / p.parent.name / f"{p.stem}.txt"
            add = merge(read_yolo(lab), preds, suppress, float(pl["iou_dedup"]), contain)
            dropped += len(preds) - len(add)
            if add:
                append_labels(lab, add)
                per_image[f"{p.parent.name}/{p.stem}"] = len(add)
                added_total += len(add)
        if (i // batch) % 100 == 0:
            print(f"  {min(i + batch, len(images))}/{len(images)} images, {added_total} boxes added")

    # Review samples: images that received new boxes, drawn with existing (grey) and added (red).
    rng = random.Random(f"{cfg['split']['seed']}:{job_name}")
    keys = sorted(per_image)
    sample = sorted(rng.sample(keys, min(int(pl["review_samples"]), len(keys))))
    for k in sample:
        split, stem = k.split("/")
        lab = read_yolo(work / "labels" / split / f"{stem}.txt")
        n_add = per_image[k]
        draw_review(work / "images" / split / f"{stem}.jpg", lab[:-n_add], lab[-n_add:], names,
                    review_dir / f"{stem}.jpg")

    report = {
        "job": job_name, "script_version": __version__, "model": str(pl[job["model"]]),
        "class_map": job["class_map"], "model_to_target": {str(k): names[v] for k, v in id_map.items()},
        "add_classes": job["add_classes"], "conf_min": conf_min, "iou_dedup": pl["iou_dedup"],
        "suppress_against": job.get("suppress_against", {}),
        "contain_against": job.get("contain_against", {}),
        "imgsz": pl["imgsz"], "images_scanned": len(images), "images_with_additions": len(per_image),
        "boxes_added": added_total, "predictions_suppressed": dropped,
        "added_per_split": {s: sum(v for k, v in per_image.items() if k.startswith(s + "/")) for s in SPLITS},
        "ran_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "review": {"status": "pending", "samples": sample, "sample_dir": str(review_dir.relative_to(work))},
        "added": per_image,
    }
    write_json(report_path, report)
    print(f"Added {added_total} boxes to {len(per_image)} images; {dropped} predictions suppressed.")
    print(f"Review {len(sample)} samples in {review_dir} and record the result with the 'review' command.")


def cmd_review(cfg: dict, job_name: str, checked: int, wrong: int, notes: str) -> None:
    _, report_path, _ = job_paths(cfg, job_name)
    report = read_json(require_file(report_path, f"Prelabel report of {job_name}"))
    if wrong > checked:
        fail("--wrong cannot exceed --checked")
    report["review"].update({
        "status": "done", "checked": checked, "wrong": wrong,
        "error_rate": round(wrong / checked, 4) if checked else None, "notes": notes,
        "reviewed_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    write_json(report_path, report)
    print(f"Review recorded: {wrong}/{checked} wrong")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--job", required=True)
    r.add_argument("--config", default=None)
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--force", action="store_true")
    v = sub.add_parser("review")
    v.add_argument("--job", required=True)
    v.add_argument("--config", default=None)
    v.add_argument("--checked", type=int, required=True)
    v.add_argument("--wrong", type=int, required=True)
    v.add_argument("--notes", default="")
    u = sub.add_parser("undo", help="remove the boxes a job added (e.g. to re-run with new thresholds)")
    u.add_argument("--job", required=True)
    u.add_argument("--config", default=None)
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.cmd == "run":
        cmd_run(cfg, args.job, args.limit, args.force)
    elif args.cmd == "review":
        cmd_review(cfg, args.job, args.checked, args.wrong, args.notes)
    else:
        cmd_undo(cfg, args.job)


if __name__ == "__main__":
    run_main(main)
