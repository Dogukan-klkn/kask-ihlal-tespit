"""helmet -> no_helmet confusion (false-violation risk) per video, with a video-level bootstrap.

Heads of one video are strongly correlated, so the uncertainty of a split-level rate is
estimated by resampling whole videos. Several models can be compared on the same videos
(paired bootstrap). CPU only; needs the predict_cache.py image predictions.

Usage: python ml/evaluate/head_confusion_by_video.py --analysis <dir v1> <dir v1.1> --out <json>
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
from common import load_config, resolve  # noqa: E402
from detection_metrics import box_iou  # noqa: E402

BUCKETS = ("<16", "16-32", ">=32")


def matched_heads(im: dict, conf_thr: float, helmet: int, no_helmet: int) -> list[tuple[int, int, float]]:
    """(true class, predicted class, GT height in original px) of class-agnostically matched heads.

    Same matching as detection_metrics.confusion: one-to-one, descending IoU, IoU >= 0.5."""
    keep = im["pconf"] >= conf_thr
    pcls, pbox = im["pcls"][keep], im["pbox"][keep]
    ious = box_iou(pbox, im["gbox"])
    out, used_p, used_g = [], set(), set()
    if not ious.size:
        return out
    pairs = np.argwhere(ious >= 0.5)
    for p, g in pairs[np.argsort(-ious[pairs[:, 0], pairs[:, 1]], kind="stable")]:
        if p in used_p or g in used_g:
            continue
        used_p.add(p)
        used_g.add(g)
        t, c = int(im["gcls"][g]), int(pcls[p])
        if t in (helmet, no_helmet) and c in (helmet, no_helmet):
            out.append((t, c, float((im["gbox"][g][3] - im["gbox"][g][1]) * im["size"][1])))
    return out


def rate(wrong: np.ndarray, total: np.ndarray) -> float | None:
    return float(wrong.sum() / total.sum()) if total.sum() else None


def bootstrap(wrong: np.ndarray, total: np.ndarray, n: int, seed: int) -> np.ndarray:
    """Ratio-of-sums per resample; wrong/total have shape (models, videos). -> (models, n)."""
    idx = np.random.default_rng(seed).integers(0, total.shape[1], size=(n, total.shape[1]))
    return wrong[:, idx].sum(-1) / np.maximum(total[:, idx].sum(-1), 1)


def interval(x: np.ndarray) -> list[float]:
    return [round(float(q), 4) for q in np.percentile(x, [2.5, 97.5])]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--analysis", nargs="+", required=True)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--bootstrap", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    h, nh = cfg["classes"].index("helmet"), cfg["classes"].index("no_helmet")
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]
    report = {"conf": args.conf, "models": [Path(a).name for a in args.analysis], "splits": {}}

    for direction, true_c, pred_c in (("helmet_as_no_helmet", h, nh), ("no_helmet_as_helmet", nh, h)):
        boots = {}
        for split in ("val", "test"):
            per_model = []
            for a in args.analysis:
                images, _ = load_split(cfg, work, split, resolve(a))
                rows: dict[str, list] = {im["video"]: [] for im in images}
                for im in images:
                    rows[im["video"]] += [(c == pred_c, px) for t, c, px in
                                          matched_heads(im, args.conf, h, nh) if t == true_c]
                per_model.append(rows)
            videos = sorted(per_model[0])
            wrong = np.array([[sum(w for w, _ in r[v]) for v in videos] for r in per_model])
            total = np.array([[len(r[v]) for v in videos] for r in per_model])
            b = bootstrap(wrong, total, args.bootstrap, args.seed)
            boots[split] = b
            res = {"videos": {v: [f"{wrong[m, i]}/{total[m, i]}" for m in range(len(per_model))]
                              for i, v in enumerate(videos)}, "models": {}}
            for m, name in enumerate(report["models"]):
                allr = [x for v in videos for x in per_model[m][v]]
                size = {}
                for k, (lo, hi) in zip(BUCKETS, ((0, 16), (16, 32), (32, 1e9))):
                    s = [w for w, px in allr if lo <= px < hi]
                    size[k] = f"{sum(s)}/{len(s)}"
                top = int(np.argmax(wrong[m]))
                loo = np.arange(len(videos)) != top
                res["models"][name] = {
                    "wrong": int(wrong[m].sum()), "matched": int(total[m].sum()),
                    "rate": rate(wrong[m], total[m]), "ci95": interval(b[m]), "by_height": size,
                    "top_video": videos[top], "rate_without_top_video": rate(wrong[m][loo], total[m][loo])}
            if len(per_model) > 1:
                res["last_minus_first"] = {"diff": rate(wrong[-1], total[-1]) - rate(wrong[0], total[0]),
                                           "ci95": interval(b[-1] - b[0])}
            report["splits"].setdefault(split, {})[direction] = res
        # independent resamples: val and test are different videos
        rng = np.random.default_rng(args.seed + 1)
        report.setdefault("test_minus_val_ci95", {})[direction] = {
            name: interval(boots["test"][m] - rng.permutation(boots["val"][m]))
            for m, name in enumerate(report["models"])}
    out = resolve(args.out)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
