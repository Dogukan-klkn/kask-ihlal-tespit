"""Run a detector once and cache its raw predictions for offline analysis (M1, PROJE.md 15.1).

Two sources, both from the val/test splits of ridesafe_split.json:
  images  the packaged dataset images (<work>/<package>/images/<split>/), low confidence floor so
          precision/recall curves and per-class thresholds can be computed offline;
  videos  every annotated frame (CVAT step, 5 FPS for RideSafe) of the split's videos at full
          resolution, as the edge would see them; used by simulate_decision.py.

Output: <out>/preds_<source>_<split>.npz with flat arrays
  item (image/frame row index), cls, conf, box (xyxy; normalized for images, pixels for videos)
and the item table (image stem, or video + frame), class names, settings and timing.

Run from the repo root (GPU, ml/.venv):
  python ml/evaluate/predict_cache.py --model models/yolo26s-helmet6-v1.pt --source images videos
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import (fail, imread, load_config, open_video, read_json, require_dir,  # noqa: E402
                    require_file, resolve, run_main)

__version__ = "1.0.0"


def flatten(results, offset: int, normalized: bool) -> dict[str, list]:
    out = {"item": [], "cls": [], "conf": [], "box": []}
    for i, r in enumerate(results):
        b = r.boxes
        n = len(b)
        if not n:
            continue
        out["item"] += [offset + i] * n
        out["cls"] += b.cls.int().tolist()
        out["conf"] += b.conf.tolist()
        out["box"] += (b.xyxyn if normalized else b.xyxy).tolist()
    return out


def save(path: Path, acc: dict[str, list], items: list, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        item=np.asarray(acc["item"], dtype=np.int32), cls=np.asarray(acc["cls"], dtype=np.int16),
        conf=np.asarray(acc["conf"], dtype=np.float32),
        box=np.asarray(acc["box"], dtype=np.float32).reshape(-1, 4),
        items=np.asarray(json.dumps(items)), meta=np.asarray(json.dumps(meta)))
    print(f"  -> {path.name}: {len(items)} items, {len(acc['conf'])} boxes")


def predict_images(model, work: Path, split: str, args) -> tuple[dict, list, float]:
    paths = sorted((work / "images" / split).glob("*.jpg"))
    if not paths:
        fail(f"No images in {work / 'images' / split}")
    acc = {"item": [], "cls": [], "conf": [], "box": []}
    t0 = time.perf_counter()
    for i in range(0, len(paths), args.batch):
        chunk = paths[i:i + args.batch]
        res = model.predict([imread(p) for p in chunk], imgsz=args.imgsz, conf=args.conf_images,
                            quantize=16 if args.half else None, device=args.device, max_det=args.max_det, verbose=False)
        for k, v in flatten(res, i, normalized=True).items():
            acc[k] += v
    return acc, [p.stem for p in paths], time.perf_counter() - t0


def predict_videos(model, cfg: dict, split_data: dict, split: str, out: Path, args):
    rs = cfg["ridesafe"]
    out_root = resolve(cfg["out_root"])
    rs_dir = require_dir(resolve(cfg["raw_root"]) / rs["dir"], "RideSafe-400 folder")
    ann_dir = require_dir(out_root / "interim" / "ridesafe" / "videos", "Converted annotations")
    videos = sorted(v for v, m in split_data["videos"].items() if m["split"] == split)
    index = {}
    for vs in {split_data["videos"][v]["videoset"] for v in videos}:
        for pat in rs["video_zips"]:
            zp = require_file(rs_dir / pat.format(videoset=vs), f"Video zip of {vs}")
            with zipfile.ZipFile(zp) as z:
                index.update({Path(n).stem: (zp, n) for n in z.namelist() if n.lower().endswith(".mp4")})
    tmp = out / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    acc = {"item": [], "cls": [], "conf": [], "box": []}
    items: list = []
    infer_s = 0.0
    try:
        for vi, v in enumerate(videos, 1):
            ann = read_json(require_file(ann_dir / f"{v}.json", f"Annotation JSON of {v}"))
            want = set(range(ann["start_frame"], ann["stop_frame"] + 1, ann["step"]))
            zp, member = index[v]
            with zipfile.ZipFile(zp) as z:
                mp4 = Path(z.extract(member, tmp))
            try:
                cap = open_video(mp4)
                batch_imgs, batch_ids = [], []
                f, last = 0, max(want)

                def flush():
                    nonlocal infer_s
                    if not batch_imgs:
                        return
                    t0 = time.perf_counter()
                    res = model.predict(batch_imgs, imgsz=args.imgsz, conf=args.conf_videos, quantize=16 if args.half else None,
                                        device=args.device, max_det=args.max_det, verbose=False)
                    infer_s += time.perf_counter() - t0
                    for k, val in flatten(res, len(items), normalized=False).items():
                        acc[k] += val
                    items.extend(batch_ids)
                    batch_imgs.clear()
                    batch_ids.clear()

                while f <= last and cap.grab():
                    if f in want:
                        ok, img = cap.retrieve()
                        if ok:
                            batch_imgs.append(img)
                            batch_ids.append([v, f])
                            if len(batch_imgs) == args.batch:
                                flush()
                    f += 1
                flush()
                cap.release()
            finally:
                mp4.unlink(missing_ok=True)
            print(f"  [{vi}/{len(videos)}] {v}: {sum(1 for it in items if it[0] == v)} frames")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return acc, items, infer_s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--model", required=True)
    ap.add_argument("--source", nargs="+", choices=["images", "videos"], default=["images", "videos"])
    ap.add_argument("--splits", nargs="+", default=["val", "test"])
    ap.add_argument("--out", default=None, help="default: <out_root>/work/analysis/<model stem>")
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf-images", type=float, default=0.01)
    ap.add_argument("--conf-videos", type=float, default=0.05)
    ap.add_argument("--max-det", type=int, default=300)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--device", default="0")
    ap.add_argument("--half", action=argparse.BooleanOptionalAction, default=True)
    args = ap.parse_args()

    from ultralytics import YOLO

    cfg = load_config(args.config)
    model_path = require_file(resolve(args.model), "Model weights")
    out = resolve(args.out) if args.out else resolve(cfg["out_root"]) / "work" / "analysis" / model_path.stem
    model = YOLO(str(model_path))
    names = [model.names[i] for i in range(len(model.names))]
    if names != cfg["classes"]:
        fail(f"Model classes {names} != config classes {cfg['classes']}")
    split_data = read_json(require_file(resolve(cfg["ridesafe"]["split_file"]), "Split file"))
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]
    for source in args.source:
        for split in args.splits:
            print(f"{source} / {split}")
            if source == "images":
                acc, items, secs = predict_images(model, require_dir(work, "Work folder"), split, args)
            else:
                acc, items, secs = predict_videos(model, cfg, split_data, split, out, args)
            meta = {"script_version": __version__, "model": str(args.model), "names": names,
                    "source": source, "split": split, "imgsz": args.imgsz, "half": args.half,
                    "conf_floor": args.conf_images if source == "images" else args.conf_videos,
                    "max_det": args.max_det, "batch": args.batch,
                    "box_format": "xyxy normalized" if source == "images" else "xyxy pixels",
                    "seconds": round(secs, 2), "ms_per_item": round(1000 * secs / max(1, len(items)), 2)}
            save(out / f"preds_{source}_{split}.npz", acc, items, meta)
            print(f"  {meta['ms_per_item']} ms/item (batch {args.batch}, half={args.half})")


if __name__ == "__main__":
    run_main(main)
