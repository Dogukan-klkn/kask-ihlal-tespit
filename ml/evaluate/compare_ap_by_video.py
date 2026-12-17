"""Paired video-level bootstrap of the AP50 difference between two models on the same split.

Frames of one video are strongly correlated, so the uncertainty of a split-level AP is estimated by
resampling whole videos (same draws for both models). CPU only; needs predict_cache.py image predictions.

Usage: python ml/evaluate/compare_ap_by_video.py --config ml/configs/prep_v2.yaml \
           --analysis <dir model A> <dir model B> --split test --out <json>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from analyze_detector import load_split  # noqa: E402
from common import load_config, resolve, run_main  # noqa: E402
from detection_metrics import average_precision, match  # noqa: E402

__version__ = "1.0.0"
MAIN_CLASSES = ("motorcycle", "rider", "helmet", "no_helmet", "plate")  # bicycle: too few in RideSafe test


def per_video_matches(images: list[dict], classes: list[int]) -> dict[str, dict[int, tuple]]:
    """video -> class -> (pred conf, tp, n_gt), IoU 0.5 same-class matching."""
    out: dict[str, dict[int, list]] = {}
    for im in images:
        v = out.setdefault(im["video"], {c: [[], [], 0] for c in classes})
        for c in classes:
            pm, gm = im["pcls"] == c, im["gcls"] == c
            tp, _ = match(im["pbox"][pm], im["pconf"][pm], im["gbox"][gm], 0.5)
            v[c][0].append(im["pconf"][pm])
            v[c][1].append(tp)
            v[c][2] += int(gm.sum())
    return {k: {c: (np.concatenate(a), np.concatenate(b), n) for c, (a, b, n) in v.items()}
            for k, v in out.items()}


def ap_of(videos: list[str], m: dict, c: int) -> float:
    conf = np.concatenate([m[v][c][0] for v in videos])
    tp = np.concatenate([m[v][c][1] for v in videos])
    return average_precision(conf, tp, sum(m[v][c][2] for v in videos))


def paired_bootstrap(a: dict, b: dict, classes: list[int], n: int, seed: int) -> dict:
    """AP of each model and B - A, overall and per class, with 95% intervals over resampled videos."""
    videos = sorted(a)
    rng = np.random.default_rng(seed)

    def stats(vs):
        pa = np.array([ap_of(vs, a, c) for c in classes])
        pb = np.array([ap_of(vs, b, c) for c in classes])
        return pa, pb

    pa, pb = stats(videos)
    draws = np.array([np.concatenate(stats(list(rng.choice(videos, len(videos))))) for _ in range(n)])
    k = len(classes)
    da, db = draws[:, :k], draws[:, k:]
    ci = lambda x: [round(float(np.nanpercentile(x, 2.5)), 4), round(float(np.nanpercentile(x, 97.5)), 4)]
    res = {"mean": {"a": round(float(np.mean(pa)), 4), "b": round(float(np.mean(pb)), 4),
                    "diff": round(float(np.mean(pb) - np.mean(pa)), 4),
                    "diff_ci95": ci(np.nanmean(db, 1) - np.nanmean(da, 1))}}
    for i, c in enumerate(classes):
        res[c] = {"a": round(float(pa[i]), 4), "b": round(float(pb[i]), 4),
                  "diff": round(float(pb[i] - pa[i]), 4), "diff_ci95": ci(db[:, i] - da[:, i])}
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--analysis", nargs=2, required=True, help="model A, model B")
    ap.add_argument("--split", default="test")
    ap.add_argument("--angles", default=None, help="optional angle CSV: also report rear videos only")
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    names = cfg["classes"]
    classes = [names.index(n) for n in MAIN_CLASSES]
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]
    m = [per_video_matches(load_split(cfg, work, args.split, resolve(d))[0], classes) for d in args.analysis]
    subsets = {"all": sorted(m[0])}
    if args.angles:
        import csv
        with open(resolve(args.angles), encoding="utf-8", newline="") as f:
            rear = {r["video"] for r in csv.DictReader(f) if r["angle"].strip() == "rear"}
        subsets["rear"] = [v for v in subsets["all"] if v in rear]
    report = {"script_version": __version__, "split": args.split, "a": args.analysis[0], "b": args.analysis[1],
              "bootstrap": args.bootstrap, "iou": 0.5}
    for s, vs in subsets.items():
        r = paired_bootstrap({v: m[0][v] for v in vs}, {v: m[1][v] for v in vs}, classes, args.bootstrap, args.seed)
        report[s] = {"videos": len(vs), **{(names[k] if isinstance(k, int) else k): v for k, v in r.items()}}
    Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    run_main(main)
