"""Image-level detector analysis from cached predictions (M1, PROJE.md 15.1; decision 56).

  * sanity check: per-class AP50 on test vs the Colab test_metrics.json;
  * per-class confidence threshold chosen on **val** (max F1), then reported on test;
  * recall by ground-truth size in ORIGINAL video pixels (head/plate height buckets, plate width
    buckets), and precision by predicted size;
  * class-agnostic confusion matrix (test all + rear subset);
  * training curve summary from results.csv / args.yaml.

Inputs: preds_images_{val,test}.npz from predict_cache.py, the package work folder labels,
converted RideSafe annotations (for original frame sizes), the test angle CSV, the Colab run files.
Output: <analysis dir>/analysis.json

Run from the repo root:
  python ml/evaluate/analyze_detector.py --analysis ml/datasets/work/analysis/yolo26s-helmet6-v1 \
      --run ml/datasets/work/runs/yolo26s_helmet6_v1_e100
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import fail, load_config, read_json, read_yolo, require_file, resolve, run_main  # noqa: E402
from detection_metrics import (average_precision, best_f1, bucket_names, confusion, match,  # noqa: E402
                               pr_curve, size_bucket)

__version__ = "1.0.0"

THRESHOLDS = np.round(np.arange(0.05, 0.951, 0.01), 2)
REF_CONF = 0.25          # edge det_conf / head_count_conf default (PROJE.md 18.1)
SIZE_CLASSES = ("helmet", "no_helmet", "plate", "rider", "motorcycle")
PLATE_WIDTH_EDGES = (40, 60, 80)  # OCR assumption: >= ~60-80 px wide plates (PROJE.md 3.2)


def load_preds(path: Path) -> tuple[dict, list, dict]:
    z = np.load(require_file(path, "Prediction cache (run predict_cache.py)"))
    items = json.loads(str(z["items"]))
    meta = json.loads(str(z["meta"]))
    per = {i: [] for i in range(len(items))}
    order = np.argsort(z["item"], kind="stable")
    item, cls, conf, box = z["item"][order], z["cls"][order], z["conf"][order], z["box"][order]
    bounds = np.searchsorted(item, np.arange(len(items) + 1))
    preds = {i: (cls[bounds[i]:bounds[i + 1]], conf[bounds[i]:bounds[i + 1]], box[bounds[i]:bounds[i + 1]])
             for i in range(len(items))}
    return preds, items, meta


def video_of(stem: str) -> str:
    # rs_<video>_<frame:06d>
    return stem[3:].rsplit("_", 1)[0]


def load_split(cfg, work: Path, split: str, analysis: Path):
    preds, stems, meta = load_preds(analysis / f"preds_images_{split}.npz")
    ann_dir = resolve(cfg["out_root"]) / "interim" / "ridesafe" / "videos"
    sizes = {}
    images = []
    for i, stem in enumerate(stems):
        v = video_of(stem)
        if v not in sizes:
            a = read_json(require_file(ann_dir / f"{v}.json", f"Annotation JSON of {v}"))
            sizes[v] = (a["width"], a["height"])
        gt = read_yolo(work / "labels" / split / f"{stem}.txt")
        gcls = np.array([g[0] for g in gt], dtype=np.int64)
        gbox = np.array([[g[1] - g[3] / 2, g[2] - g[4] / 2, g[1] + g[3] / 2, g[2] + g[4] / 2] for g in gt],
                        dtype=np.float64).reshape(-1, 4)
        pcls, pconf, pbox = preds[i]
        images.append({"stem": stem, "video": v, "size": sizes[v], "gcls": gcls, "gbox": gbox,
                       "pcls": pcls.astype(np.int64), "pconf": pconf.astype(np.float64),
                       "pbox": pbox.astype(np.float64)})
    return images, meta


def per_class_matches(images: list[dict], nc: int):
    """For each class: concatenated pred conf / tp, and per-GT (matched pred conf or -1, w, h px)."""
    out = {c: {"conf": [], "tp": [], "gt_conf": [], "gt_w": [], "gt_h": [], "p_h": []} for c in range(nc)}
    for im in images:
        W, H = im["size"]
        for c in range(nc):
            pm, gm = im["pcls"] == c, im["gcls"] == c
            pb, pc, gb = im["pbox"][pm], im["pconf"][pm], im["gbox"][gm]
            tp, g2p = match(pb, pc, gb, 0.5)
            d = out[c]
            d["conf"].append(pc)
            d["tp"].append(tp)
            d["p_h"].append((pb[:, 3] - pb[:, 1]) * H)
            d["gt_conf"].append(np.where(g2p >= 0, pc[np.maximum(g2p, 0)] if len(pc) else -1, -1.0))
            d["gt_w"].append((gb[:, 2] - gb[:, 0]) * W)
            d["gt_h"].append((gb[:, 3] - gb[:, 1]) * H)
    return {c: {k: np.concatenate(v) if v else np.zeros(0) for k, v in d.items()} for c, d in out.items()}


def class_summary(m: dict, thr: float) -> dict:
    n_gt = len(m["gt_conf"])
    c = pr_curve(m["conf"], m["tp"], n_gt, np.array([thr]))
    return {"threshold": thr, "precision": round(float(c["precision"][0]), 4),
            "recall": round(float(c["recall"][0]), 4), "f1": round(float(c["f1"][0]), 4), "n_gt": n_gt}


def recall_by_size(m: dict, thr: float, key: str = "gt_h", edges=None) -> dict:
    out = {}
    sizes = m[key]
    names = bucket_names(edges) if edges else bucket_names()
    buckets = np.array([size_bucket(s, edges) if edges else size_bucket(s) for s in sizes])
    for b in names:
        sel = buckets == b
        n = int(sel.sum())
        out[b] = {"n_gt": n, "recall": round(float((m["gt_conf"][sel] >= thr).mean()), 4) if n else None}
    return out


def precision_by_size(m: dict, thr: float) -> dict:
    keep = m["conf"] >= thr
    buckets = np.array([size_bucket(h) for h in m["p_h"]]) if len(m["p_h"]) else np.array([])
    out = {}
    for b in bucket_names():
        sel = keep & (buckets == b) if len(buckets) else np.zeros(0, bool)
        n = int(sel.sum())
        out[b] = {"n_pred": n, "precision": round(float(m["tp"][sel].mean()), 4) if n else None}
    return out


def confusion_total(images: list[dict], nc: int, conf_thr: float) -> np.ndarray:
    total = np.zeros((nc + 1, nc + 1), dtype=np.int64)
    for im in images:
        keep = im["pconf"] >= conf_thr
        total += confusion(im["pcls"][keep], im["pbox"][keep], im["gcls"], im["gbox"], nc, 0.5)
    return total


def training_summary(run: Path) -> dict:
    rows = list(csv.DictReader(open(require_file(run / "results.csv", "results.csv"), encoding="utf-8")))
    args = yaml.safe_load(open(require_file(run / "args.yaml", "args.yaml"), encoding="utf-8"))
    ep = [int(r["epoch"]) for r in rows]
    fit = [float(r["metrics/mAP50-95(B)"]) for r in rows]   # Ultralytics fitness for YOLO26 = mAP50-95
    best = int(np.argmax(fit))
    t = [float(r["time"]) for r in rows]
    dts = [t[0]] + [b - a if b > a else b for a, b in zip(t, t[1:])]   # time resets after a resume
    resumes = [ep[i] for i in range(1, len(t)) if t[i] < t[i - 1]]
    return {
        "epochs_planned": args.get("epochs"), "epochs_run": ep[-1], "patience": args.get("patience"),
        "early_stopped": ep[-1] < args.get("epochs", ep[-1]),
        "best_epoch": ep[best], "best_val": {k: float(rows[best][f"metrics/{k}(B)"])
                                            for k in ("precision", "recall", "mAP50", "mAP50-95")},
        "last_val": {k: float(rows[-1][f"metrics/{k}(B)"]) for k in ("precision", "recall", "mAP50", "mAP50-95")},
        "val_precision_range": [min(float(r["metrics/precision(B)"]) for r in rows),
                                max(float(r["metrics/precision(B)"]) for r in rows)],
        "lr_pg0_last": float(rows[-1]["lr/pg0"]), "lr_pg0_max": max(float(r["lr/pg0"]) for r in rows),
        "train_box_loss_first_last": [float(rows[0]["train/box_loss"]), float(rows[-1]["train/box_loss"])],
        "train_cls_loss_first_last": [float(rows[0]["train/cls_loss"]), float(rows[-1]["train/cls_loss"])],
        "val_cls_loss_min_epoch": ep[int(np.argmin([float(r["val/cls_loss"]) for r in rows]))],
        "seconds_per_epoch_median": float(np.median(dts)), "resumed_at_epochs": resumes,
        "batch": args.get("batch"), "imgsz": args.get("imgsz"), "optimizer": args.get("optimizer"),
        "lr0": args.get("lr0"), "close_mosaic": args.get("close_mosaic"),
        "mosaic_closed_reached": ep[-1] > args.get("epochs", 0) - args.get("close_mosaic", 0),
    }


def analyse_split(images, names, thresholds_val=None):
    nc = len(names)
    m = per_class_matches(images, nc)
    res = {"images": len(images), "per_class": {}}
    for c, name in enumerate(names):
        d = m[c]
        n_gt = len(d["gt_conf"])
        curve = pr_curve(d["conf"], d["tp"], n_gt, THRESHOLDS)
        bf = best_f1(curve) if n_gt else None
        entry = {"n_gt": n_gt, "AP50": round(average_precision(d["conf"], d["tp"], n_gt), 4),
                 "at_0.25": class_summary(d, REF_CONF),
                 "best_f1_here": {k: round(v, 4) for k, v in bf.items()} if bf else None}
        if thresholds_val:
            entry["at_val_threshold"] = class_summary(d, thresholds_val[name])
        if name in SIZE_CLASSES:
            thr = thresholds_val[name] if thresholds_val else bf["threshold"]
            entry["recall_by_height_px"] = {"at_0.25": recall_by_size(d, REF_CONF),
                                            "at_val_threshold": recall_by_size(d, thr)}
            entry["precision_by_pred_height_px"] = {"at_0.25": precision_by_size(d, REF_CONF)}
            if name == "plate":
                entry["recall_by_width_px"] = {"at_0.25": recall_by_size(d, REF_CONF, "gt_w", PLATE_WIDTH_EDGES)}
        res["per_class"][name] = entry
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--analysis", required=True, help="folder with preds_images_{val,test}.npz")
    ap.add_argument("--run", required=True, help="Colab run folder copy (results.csv, args.yaml, test_metrics.json)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    names = cfg["classes"]
    nc = len(names)
    analysis, run = resolve(args.analysis), resolve(args.run)
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]

    val, meta_val = load_split(cfg, work, "val", analysis)
    test, meta_test = load_split(cfg, work, "test", analysis)
    with open(resolve(cfg["ridesafe"]["angles_file"]), encoding="utf-8", newline="") as f:
        angles = {r["video"]: r["angle"].strip() for r in csv.DictReader(f)}
    rear = [im for im in test if angles.get(im["video"]) == "rear"]
    if not rear:
        fail("No rear-labelled test videos in the angle file")

    report = {"script_version": __version__, "model": meta_val["model"], "imgsz": meta_val["imgsz"],
              "conf_floor": meta_val["conf_floor"], "ms_per_image_incl_decode": {
                  "val": meta_val["ms_per_item"], "test": meta_test["ms_per_item"]},
              "reference_conf": REF_CONF, "size_unit": "original video pixels"}

    # 1) thresholds on val (decision 56)
    rv = analyse_split(val, names)
    thr = {n: rv["per_class"][n]["best_f1_here"]["threshold"] for n in names}
    report["val"] = rv
    report["recommended_conf_val_max_f1"] = thr

    # 2) test and rear subset with the val thresholds
    report["test_all"] = analyse_split(test, names, thr)
    report["test_rear"] = analyse_split(rear, names, thr)
    report["test_rear"]["videos"] = sorted({im["video"] for im in rear})

    # 3) sanity check against Colab (Ultralytics) test AP50
    colab = read_json(require_file(run / "test_metrics.json", "test_metrics.json"))["per_class"]
    report["sanity_AP50_test"] = {n: {"ours": report["test_all"]["per_class"][n]["AP50"],
                                      "colab": round(colab[n]["mAP50"], 4)} for n in names}

    # 4) confusion matrices [pred][true], last index = background
    report["confusion"] = {"conf": REF_CONF, "iou": 0.5, "orientation": "[pred][true], index nc = background",
                           "classes": names + ["background"],
                           "test_all": confusion_total(test, nc, REF_CONF).tolist(),
                           "test_rear": confusion_total(rear, nc, REF_CONF).tolist(),
                           "val": confusion_total(val, nc, REF_CONF).tolist()}

    # 5) training curve
    report["training"] = training_summary(run)

    out = analysis / "analysis.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report["sanity_AP50_test"], indent=1))
    print("val max-F1 thresholds:", thr)
    print(f"-> {out}")


if __name__ == "__main__":
    run_main(main)
