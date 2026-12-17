"""Index RodoSol-ALPR annotations (PROJE.md 13.2 e, 13.3 step 13).

The images stay inside the downloaded zip (datasets_raw is read-only); later steps read them from
there. Each image has one plate: text, layout (Brazilian / Mercosur), vehicle type and four corner
points. The axis-aligned box is the bounding box of the corners, clipped to the image. The official
split (split.txt: training / validation / testing) is kept.

Usage: python ml/scripts/convert_rodosol.py --config ml/configs/ocr.yaml
"""
from __future__ import annotations

import argparse
import csv
import io
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from PIL import Image

from common import fail, load_config, require_file, resolve, run_main, write_json

__version__ = "1.0.0"
FIELDS = ["image", "subset", "split", "type", "layout", "text", "lines", "width", "height",
          "corners", "x0", "y0", "x1", "y1"]
SPLITS = {"training": "train", "validation": "val", "testing": "test"}


def parse_annotation(text: str) -> dict:
    """RodoSol .txt -> {type, plate, layout, corners[(x, y) * 4]}."""
    out = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, val = (s.strip() for s in line.split(":", 1))
        out[key] = val
    missing = {"type", "plate", "layout", "corners"} - set(out)
    if missing:
        raise ValueError(f"missing fields {sorted(missing)}")
    pts = [tuple(int(v) for v in p.split(",")) for p in out["corners"].split()]
    if len(pts) != 4:
        raise ValueError(f"expected 4 corners, got {len(pts)}")
    return {"type": out["type"], "plate": out["plate"], "layout": out["layout"], "corners": pts}


def corner_box(corners: list[tuple[int, int]], width: int, height: int) -> tuple[int, int, int, int]:
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    x0, y0 = max(0, min(xs)), max(0, min(ys))
    x1, y1 = min(width, max(xs)), min(height, max(ys))
    if x1 <= x0 or y1 <= y0:
        raise ValueError("corner box is empty after clipping")
    return x0, y0, x1, y1


def plate_lines(vehicle_type: str) -> int:
    """RodoSol: motorcycle plates have two rows (3 letters / 4 characters), car plates one."""
    return 2 if vehicle_type == "motorcycle" else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    rc = cfg["rodosol"]
    zpath = require_file(resolve(cfg["raw_root"]) / rc["zip"], "RodoSol zip")
    out = resolve(cfg["out_root"]) / rc["index"]
    if out.exists():
        fail(f"{out} exists; delete it to rebuild the index")

    rows, problems = [], Counter()
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        root = PurePosixPath(names[0]).parts[0]
        split_name = f"{root}/split.txt"
        split = {}
        for line in z.read(split_name).decode("utf-8").splitlines():
            path, part = line.strip().split(";")
            split[str(PurePosixPath(root) / PurePosixPath(path).relative_to("."))] = SPLITS[part]
        for img in sorted(n for n in names if n.endswith(".jpg")):
            ann = parse_annotation(z.read(img[:-4] + ".txt").decode("utf-8"))
            if ann["type"] not in rc["types"]:
                problems[f"type_{ann['type']}"] += 1
                continue
            if img not in split:
                problems["not_in_split"] += 1
                continue
            with Image.open(io.BytesIO(z.read(img))) as im:
                w, h = im.size
            try:
                x0, y0, x1, y1 = corner_box(ann["corners"], w, h)
            except ValueError:
                problems["empty_box"] += 1
                continue
            rows.append({"image": img, "subset": PurePosixPath(img).parent.name, "split": split[img],
                         "type": ann["type"], "layout": ann["layout"], "text": ann["plate"],
                         "lines": plate_lines(ann["type"]), "width": w, "height": h,
                         "corners": " ".join(f"{x},{y}" for x, y in ann["corners"]),
                         "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    if len(rows) + sum(problems.values()) != len(split):
        fail(f"{len(rows)} rows + {sum(problems.values())} skipped != {len(split)} images in split.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, FIELDS, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    stats = Counter((r["type"], r["layout"], r["split"]) for r in rows)
    report = {"script_version": __version__, "zip": str(zpath.name), "rows": len(rows), "skipped": dict(problems),
              "by_type_layout_split": {"/".join(k): v for k, v in sorted(stats.items())}}
    write_json(out.with_suffix(".json"), report)
    print(report)


if __name__ == "__main__":
    run_main(main)
