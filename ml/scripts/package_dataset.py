"""Package the work folder into an immutable, versioned zip (PROJE.md 13.3 step 7, 14.2).

Zip layout (unzip -d <LOCAL> gives <LOCAL>/data.yaml as the Colab notebook expects):
  data.yaml, manifest.json, meta/ridesafe_split.json, images/{train,val,test}/, labels/{train,val,test}/

- Refuses to overwrite an existing zip: a new data version means a new name (helmet6_vN).
- Refuses to package while a pre-label review is pending (13.3 rule 3), unless --allow-pending-review.
- Verifies that no video appears in more than one split.

Usage: python ml/scripts/package_dataset.py [--config ...] [--stats-only]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from common import (SPLITS, fail, git_commit, load_config, read_json, read_yolo, require_dir,
                    require_file, resolve, run_main, write_json)

__version__ = "1.1.0"


def dataset_stats(work: Path, names: list[str]) -> dict:
    per_split = {}
    for s in SPLITS:
        imgs = sorted((work / "images" / s).glob("*.jpg"))
        boxes = Counter()
        empty = 0
        for p in imgs:
            lab = read_yolo(work / "labels" / s / f"{p.stem}.txt")
            if not lab:
                empty += 1
            boxes.update(names[c] for c, *_ in lab)
        per_split[s] = {"images": len(imgs), "empty_images": empty,
                        "boxes": {n: boxes.get(n, 0) for n in names}}
    total_imgs = sum(v["images"] for v in per_split.values())
    total_empty = sum(v["empty_images"] for v in per_split.values())
    return {
        "per_split": per_split,
        "total": {"images": total_imgs, "empty_images": total_empty,
                  "empty_ratio": round(total_empty / total_imgs, 4) if total_imgs else 0.0,
                  "boxes": {n: sum(v["boxes"][n] for v in per_split.values()) for n in names}},
    }


def video_split_check(index_csv: Path) -> dict:
    videos: dict[str, set[str]] = defaultdict(set)
    with open(index_csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            videos[r["video"]].add(r["split"])
    leaks = {v: sorted(s) for v, s in videos.items() if len(s) > 1}
    if leaks:
        fail(f"Video leakage across splits: {list(leaks.items())[:5]}")
    count = Counter(next(iter(s)) for s in videos.values())
    return {s: count.get(s, 0) for s in SPLITS}


def riders_per_motor_by_split(assoc: dict, split: dict) -> dict:
    out = {s: Counter() for s in SPLITS}
    for video, motors in assoc.items():
        meta = split["videos"].get(video)
        if not meta:
            continue
        for m in motors.values():
            n = len(m["rider_tracks"])
            out[meta["split"]]["3+" if n >= 3 else str(n)] += 1
    return {s: dict(sorted(c.items())) for s, c in out.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--stats-only", action="store_true", help="only compute and print statistics")
    ap.add_argument("--allow-pending-review", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    names = cfg["classes"]
    pkg = cfg["package"]["name"]
    out_root = resolve(cfg["out_root"])
    work = require_dir(out_root / "work" / pkg, "Work folder (run extract_frames.py first)")
    split_path = require_file(resolve(cfg["ridesafe"]["split_file"]), "Split file")
    split = read_json(split_path)
    interim = out_root / "interim" / "ridesafe"
    assoc = read_json(require_file(interim / "associations.json", "associations.json"))
    convert_summary = read_json(require_file(interim / "convert_summary.json", "convert_summary.json"))

    stats = dataset_stats(work, names)
    stats["videos_per_split"] = video_split_check(require_file(work / "frames_index.csv", "frames_index.csv"))
    stats["riders_per_motor_track_by_split"] = riders_per_motor_by_split(assoc, split)
    write_json(work / "package_stats.json", stats)
    print(yaml.safe_dump(stats, sort_keys=False, allow_unicode=True))
    if args.stats_only:
        return

    prelabels = []
    for rp in sorted(work.glob("prelabel_*.json")):
        r = read_json(rp)
        r.pop("added", None)
        r["review"].pop("samples", None)
        if r["review"]["status"] != "done" and not args.allow_pending_review:
            fail(f"Pre-label review of job '{r['job']}' is pending; record it with prelabel.py review")
        prelabels.append(r)

    for sp in sorted(work.glob("source_*.json")):
        if read_json(sp)["review"]["status"] != "done" and not args.allow_pending_review:
            fail(f"Review of extra source '{sp.stem}' is pending")

    zip_path = out_root / f"{pkg}.zip"
    if zip_path.exists():
        fail(f"{zip_path.name} already exists. Packages are immutable; bump the version instead.")

    data_yaml = {"path": ".", "train": "images/train", "val": "images/val", "test": "images/test",
                 "nc": len(names), "names": {i: n for i, n in enumerate(names)}}
    manifest = {
        "name": pkg,
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "script_versions": {"package_dataset": __version__},
        "classes": names,
        "sources": [{
            "name": "RideSafe-400", "license": "CC BY-NC-SA",
            "videosets": list(split["videosets"]),
            "class_map": cfg["ridesafe"]["label_map"],
            "annotation_step": cfg["ridesafe"]["annotation_step"],
            "convert_summary": convert_summary,
        }],
        "extra_sources": [read_json(p) for p in sorted(work.glob("source_*.json"))],
        "frame_sampling": cfg["frame_sampling"],
        "split": {"by": split["by"], "seed": split["seed"], "ratios": split["ratios"],
                  "guard_minutes": split.get("guard_minutes"),
                  "file": "meta/ridesafe_split.json", "videos_per_split": stats["videos_per_split"]},
        "prelabel": prelabels,
        "stats": stats,
        "notes": ["helmet/no_helmet boxes verified to be head-level (PROJE.md 13.5 conversion not needed)"],
    }

    tmp = zip_path.with_suffix(".zip.part")
    n_files = 0
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr("data.yaml", yaml.safe_dump(data_yaml, sort_keys=False), zipfile.ZIP_DEFLATED)
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2),
                   zipfile.ZIP_DEFLATED)
        z.write(split_path, "meta/ridesafe_split.json", zipfile.ZIP_DEFLATED)
        for s in SPLITS:
            for p in sorted((work / "images" / s).glob("*.jpg")):
                z.write(p, f"images/{s}/{p.name}", zipfile.ZIP_STORED)  # JPEG is already compressed
                lab = work / "labels" / s / f"{p.stem}.txt"
                if lab.is_file():
                    z.write(lab, f"labels/{s}/{lab.name}", zipfile.ZIP_DEFLATED)
                n_files += 1
    tmp.rename(zip_path)
    write_json(work / f"{pkg}_manifest.json", manifest)
    print(f"Wrote {zip_path} ({zip_path.stat().st_size / 1e9:.2f} GB, {n_files} images)")


if __name__ == "__main__":
    run_main(main)
