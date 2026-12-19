"""Build the OCR recognition fine-tune package (decision 75, PLAN F8).

Line images are made exactly as the edge reads them (decision 72): plate crop -> (size degradation) ->
7.3 enhancement -> fixed line bands -> one image per line. Sources:
  RodoSol train, motorcycle   two lines (RodoSol bands); labels: first 3 characters / the rest
  RodoSol train, car          one line, band below the city/country strip (finetune.car_band)
  synthetic Turkish (hard)    two lines (Turkish bands); labels from the generator index (support data)
Each RodoSol training image gives `variants` samples: its source size plus random smaller plate widths
(degraded like the evaluation sweep, with random blur/JPEG). TR250 is never used (independent test).

Outputs (finetune.out):
  train/, val/, test/                line images
  train_all.txt, train_no_car.txt    PaddleOCR label lists ("<path>\\t<text>"); the car ablation compares them
  val.txt                            RodoSol val motorcycle lines (training-time check)
  test.txt + test_lines.csv          RodoSol test motorcycles and hard synthetic test at the sweep widths,
                                     for predictions on Colab (base vs fine-tuned), scored locally
  stats.json                         line counts by source (motorcycle vs car vs synthetic)
and <out>.zip for Google Drive.

--addon (decision 83, finetune_addon): train_v2.txt = train_no_car.txt of the package above + one-line
synthetic Turkish plates (in place of the RodoSol cars); val_v2.txt = RodoSol + synthetic two-line and
one-line lines. Only the new images are stored; paths are relative to the folder that holds both packages.

Run:  ml\\ocr\\.venv\\Scripts\\python ml/scripts/build_ocr_finetune.py --config ml/configs/ocr.yaml
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))

from common import fail, imread, imwrite_jpg, load_config, require_file, resolve  # noqa: E402
from eval_ocr import band_rects, degrade, padded_box, preprocess  # noqa: E402

__version__ = "1.1.0"


# ---------- pure helpers (unit tested) ----------

def rodosol_line_labels(text: str, vehicle: str) -> list[str]:
    """Motorcycle plates: 3 letters on top, 4 characters below (Brazilian and Mercosur); cars: one line."""
    if vehicle == "motorcycle":
        if len(text) != 7:
            raise ValueError(f"unexpected motorcycle plate {text!r}")
        return [text[:3], text[3:]]
    return [text]


def sample_widths(src_w: int, n: int, lo: int, hi: int, rng: random.Random) -> list[int | None]:
    """None (source size) plus n-1 random smaller widths in [lo, min(hi, src_w - 1)]."""
    out: list[int | None] = [None]
    top = min(hi, src_w - 1)
    for _ in range(n - 1):
        if top >= lo:
            out.append(rng.randint(lo, top))
    return out


def cap_height(img, max_h: int):
    import cv2
    h, w = img.shape[:2]
    if h <= max_h:
        return img
    return cv2.resize(img, (max(1, round(w * max_h / h)), max_h), interpolation=cv2.INTER_AREA)


def label_line(rel: str, text: str) -> str:
    if "\t" in text or "\n" in text:
        raise ValueError("label contains a tab or newline")
    return f"{rel}\t{text}"


# ---------- build ----------

def line_images(crop, width, blur, jpeg, ev: dict, bands: list):
    c = crop if width is None else degrade(crop, int(width), blur, jpeg)
    img = preprocess(c, "enhance", ev["enhance"])
    h, w = img.shape[:2]
    return [img[y0:y1, x0:x1] for x0, y0, x1, y1 in band_rects(bands, w, h)]


def write_zip(out: Path) -> None:
    zpath = out.with_suffix(".zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as zf:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                zf.write(p, f"{out.name}/{p.relative_to(out).as_posix()}")
    print(f"-> {zpath} ({zpath.stat().st_size / 1e6:.0f} MB)")


def text_box_image(img, box, ev: dict):
    """Enhance the whole plate crop (7.3), then cut the text box out of it, as the joint OCR pipeline does."""
    w = img.shape[1]
    g = preprocess(img, "enhance", ev["enhance"])
    k = g.shape[1] / w
    x0, y0, x1, y1 = (int(round(v * k)) for v in box)
    return g[y0:y1, x0:x1]


def build_addon(cfg: dict, no_zip: bool) -> None:
    ac, fc, ev = cfg["finetune_addon"], cfg["finetune"], cfg["eval"]
    root = resolve(cfg["out_root"])
    out, base = root / ac["out"], root / ac["base"]
    if (out / "stats.json").exists():
        fail(f"{out} exists; remove it to rebuild")
    stats: Counter = Counter()

    def base_list(name: str) -> list[str]:
        return [f"{base.name}/{x}" for x in (base / name).read_text(encoding="utf-8").splitlines() if x]

    def save(split: str, name: str, img, text: str) -> str:
        rel = f"{split}/{name}.jpg"
        imwrite_jpg(out / rel, cap_height(img, int(fc["max_line_height"])), int(fc["jpeg_save"]))
        return label_line(f"{out.name}/{rel}", text)

    train = base_list("train_no_car.txt")
    stats["train_from_base"] = len(train)
    val = random.Random(f"val-v2-{fc['seed']}").sample(base_list("val.txt"), int(ac["rodosol_val_lines"]))
    stats["val_rodosol"] = len(val)
    oroot = root / ac["one_line_dir"]
    for r in csv.DictReader(open(require_file(oroot / "index.csv", "one-line synthetic index"), encoding="utf-8")):
        img = text_box_image(imread(oroot / r["split"] / f"{r['id']}.jpg"), [int(r[k]) for k in ("x0", "y0", "x1", "y1")], ev)
        (train if r["split"] == "train" else val).append(save(r["split"], f"one_{r['id']}", img, r["label"]))
        stats[f"{r['split']}_one_line"] += 1
    vroot = root / ac["two_line_val_dir"]
    for r in csv.DictReader(open(require_file(vroot / "index.csv", "two-line val index"), encoding="utf-8")):
        img = imread(vroot / r["split"] / f"{r['id']}.jpg")
        for li, (line, text) in enumerate(zip(line_images(img, None, 0, 0, ev, cfg["lines"]["fixed_bands_tr"]), (r["line1"], r["line2"]))):
            val.append(save("val", f"syn_{r['id']}_l{li}", line, text))
            stats["val_two_line"] += 1
    for name, entries in (("train_v2", train), ("val_v2", val)):
        (out / f"{name}.txt").write_text("\n".join(entries) + "\n", encoding="utf-8")
        stats[f"list_{name}"] = len(entries)
    (out / "stats.json").write_text(json.dumps({"script_version": __version__, "addon": ac, "counts": dict(sorted(stats.items()))},
                                               indent=1), encoding="utf-8")
    print(json.dumps(dict(sorted(stats.items())), indent=1))
    if not no_zip:
        write_zip(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--limit", type=int, default=None, help="per source, for a quick check")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--addon", action="store_true", help="add-on package of the last fine-tune (finetune_addon)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.addon:
        build_addon(cfg, args.no_zip)
        return
    fc, ev, lc = cfg["finetune"], cfg["eval"], cfg["lines"]
    out = resolve(cfg["out_root"]) / fc["out"]
    if (out / "stats.json").exists():
        fail(f"{out} exists; remove it to rebuild")
    rng = random.Random(f"ocr-finetune-{fc['seed']}")
    lists: dict[str, list[str]] = {"train_all": [], "train_no_car": [], "val": [], "test": []}
    stats: Counter = Counter()
    test_rows = []
    max_h = int(fc["max_line_height"])

    rows = list(csv.DictReader(open(resolve(cfg["out_root"]) / cfg["rodosol"]["index"], encoding="utf-8")))
    z = zipfile.ZipFile(require_file(resolve(cfg["raw_root"]) / cfg["rodosol"]["zip"], "RodoSol zip"))
    import cv2

    def rodosol_crop(r):
        im = cv2.imdecode(np.frombuffer(z.read(r["image"]), np.uint8), cv2.IMREAD_COLOR)
        h, w = im.shape[:2]
        x0, y0, x1, y1 = padded_box(*(int(r[k]) for k in ("x0", "y0", "x1", "y1")), float(ev["crop_pad"]), w, h)
        return im[y0:y1, x0:x1]

    def save(split: str, name: str, img) -> str:
        rel = f"{split}/{name}.jpg"
        imwrite_jpg(out / rel, cap_height(img, max_h), int(fc["jpeg_save"]))
        return rel

    # RodoSol train (motorcycle + car) and val (motorcycle)
    for split, types, variants in (("train", fc["rodosol_train_types"], int(fc["variants"])),
                                   ("val", ["motorcycle"], int(fc["val_variants"]))):
        sel = [r for r in rows if r["split"] == split and r["type"] in types]
        if split == "val" and fc.get("val_images"):
            sel = sorted(random.Random(f"val-{fc['seed']}").sample(sel, min(len(sel), int(fc["val_images"]))),
                         key=lambda r: r["image"])
        if args.limit:
            sel = [r for t in types for r in [x for x in sel if x["type"] == t][:args.limit]]
        for r in sel:
            crop = rodosol_crop(r)
            vehicle = r["type"]
            bands = lc["fixed_bands"] if vehicle == "motorcycle" else [fc["car_band"]]
            labels = rodosol_line_labels(r["text"], vehicle)
            stem = r["image"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
            for v, width in enumerate(sample_widths(crop.shape[1], variants, *fc["width_range"], rng)):
                blur, jpeg = rng.uniform(*fc["blur_sigma"]), rng.randint(*fc["jpeg_quality"])
                for li, (img, text) in enumerate(zip(line_images(crop, width, blur, jpeg, ev, bands), labels)):
                    entry = label_line(save(split, f"rs_{vehicle[0]}_{stem}_v{v}_l{li}", img), text)
                    if split == "val":
                        lists["val"].append(entry)
                    else:
                        lists["train_all"].append(entry)
                        if vehicle == "motorcycle":
                            lists["train_no_car"].append(entry)
                    stats[f"{split}_{vehicle}_lines"] += 1
            stats[f"{split}_{vehicle}_images"] += 1

    # Synthetic Turkish (hard profile) train: support data, two lines each
    sroot = resolve(cfg["out_root"]) / fc["synth_dir"]
    srows = [r for r in csv.DictReader(open(require_file(sroot / "index.csv", "hard synthetic index"), encoding="utf-8"))
             if r["split"] == "train"]
    for r in srows[:args.limit] if args.limit else srows:
        img = imread(sroot / "train" / f"{r['id']}.jpg")
        for li, (line, text) in enumerate(zip(line_images(img, None, 0, 0, ev, lc["fixed_bands_tr"]), (r["line1"], r["line2"]))):
            entry = label_line(save("train", f"syn_{r['id']}_l{li}", line), text)
            lists["train_all"].append(entry)
            lists["train_no_car"].append(entry)
            stats["train_synthetic_lines"] += 1
        stats["train_synthetic_images"] += 1

    # Test lines at the sweep widths (fixed degradation as in eval_ocr.py)
    widths = [None] + [int(w) for w in fc["test_widths"]]
    blur, jpeg = float(ev["blur_sigma"]), int(ev["jpeg_quality"])
    tests = [("rodosol", r) for r in rows if r["split"] == "test" and r["type"] == "motorcycle"]
    tests += [("synth", r) for r in csv.DictReader(open(require_file(sroot / "index.csv", "hard synthetic index"), encoding="utf-8"))
              if r["split"] == "test"]
    if args.limit:
        tests = [t for t in tests if t[0] == "rodosol"][:args.limit] + [t for t in tests if t[0] == "synth"][:args.limit]
    for kind, r in tests:
        crop = rodosol_crop(r) if kind == "rodosol" else imread(sroot / "test" / f"{r['id']}.jpg")
        bands = lc["fixed_bands"] if kind == "rodosol" else lc["fixed_bands_tr"]
        pid = r["image"].rsplit("/", 1)[-1].rsplit(".", 1)[0] if kind == "rodosol" else r["id"]
        truth = r["text"]
        labels = rodosol_line_labels(truth, "motorcycle") if kind == "rodosol" else [r["line1"], r["line2"]]
        for width in widths:
            if width is not None and width >= crop.shape[1]:
                continue
            wname = "orig" if width is None else str(width)
            for li, (img, text) in enumerate(zip(line_images(crop, width, blur, jpeg, ev, bands), labels)):
                rel = save("test", f"{kind}_{pid}_w{wname}_l{li}", img)
                lists["test"].append(label_line(rel, text))
                test_rows.append({"path": rel, "set": kind, "plate_id": pid, "group": truth, "layout": r.get("layout") or r.get("format"),
                                  "width": wname, "src_width": crop.shape[1], "line": li, "truth_line": text, "truth": truth})
            stats[f"test_{kind}_plates"] += 1

    for name, entries in lists.items():
        (out / f"{name}.txt").write_text("\n".join(entries) + "\n", encoding="utf-8")
    with (out / "test_lines.csv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(test_rows[0]))
        wr.writeheader()
        wr.writerows(test_rows)
    stats.update({f"list_{k}": len(v) for k, v in lists.items()})
    (out / "stats.json").write_text(json.dumps({"script_version": __version__, "finetune": fc, "counts": dict(sorted(stats.items()))},
                                               indent=1), encoding="utf-8")
    print(json.dumps(dict(sorted(stats.items())), indent=1))
    if not args.no_zip:
        write_zip(out)


if __name__ == "__main__":
    main()
