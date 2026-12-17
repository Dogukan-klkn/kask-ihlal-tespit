"""Plate width vs OCR success, detector plate recall and RideSafe plate widths (PLAN F8, user request).

Inputs:
  --reads    reads.jsonl of eval_ocr.py runs with the size sweep (one or more folders)
  detector   cached v2 predictions on the clean RideSafe val/test images (report.detector_analysis)
  RideSafe   interim per-video annotations of the same val/test videos

Single-crop system success at width w = detector plate recall in [w, next width) x OCR exact match at w.
The edge reads up to best_n crops per track and votes (PROJE.md 7.6); this report does not model that.

Outputs (in --out): plate_width.json and plate_width.png.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))

from common import load_config, require_file, resolve  # noqa: E402
from eval_ocr import group_bootstrap  # noqa: E402

__version__ = "1.1.0"


# ---------- pure helpers (unit tested) ----------

def is_hit(r: dict, field: str) -> bool:
    return (r.get(field) or "") in r["truths"]


def exact_by_width(reads: list[dict], field: str, n_boot: int, seed: int) -> dict:
    """{width: {n, exact, ci}} with group (plate) bootstrap intervals; width 'orig' = unscaled crop."""
    by = defaultdict(list)
    for r in reads:
        by[str(r["width"])].append(r)
    out = {}
    for w, rs in by.items():
        hits = [float(is_hit(r, field)) for r in rs]
        out[w] = {"n": len(rs), "exact": round(float(np.mean(hits)), 4),
                  "ci": group_bootstrap([r["group"] for r in rs], hits, n_boot, seed)}
    return out


def recall_in_bins(widths: np.ndarray, hit: np.ndarray, edges: list[float]) -> list[dict]:
    """Recall per [edges[i], edges[i+1]) bin; the last bin is open-ended."""
    out = []
    for i, lo in enumerate(edges):
        hi = edges[i + 1] if i + 1 < len(edges) else np.inf
        sel = (widths >= lo) & (widths < hi)
        n = int(sel.sum())
        out.append({"from": lo, "to": None if hi == np.inf else hi, "n": n,
                    "recall": round(float(hit[sel].mean()), 4) if n else None})
    return out


def link_plates_to_motorcycles(objs: list[dict]) -> list[tuple[int, float]]:
    """One frame: (motorcycle track id, plate width) for every plate whose centre lies in a motorcycle
    box (smallest such box). RideSafe plates have no track of their own."""
    ms = [o for o in objs if o["c"] == "motorcycle"]
    out = []
    for o in objs:
        if o["c"] != "plate":
            continue
        b = o["b"]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        inside = [m for m in ms if m["b"][0] <= cx <= m["b"][2] and m["b"][1] <= cy <= m["b"][3]]
        if inside:
            m = min(inside, key=lambda m: (m["b"][2] - m["b"][0]) * (m["b"][3] - m["b"][1]))
            out.append((m["t"], b[2] - b[0]))
    return out


def min_reliable_width(widths: list[int], success: list[float | None], level: float) -> int | None:
    """Smallest width from which success stays >= level at every larger measured width."""
    best = None
    for w, s in sorted(zip(widths, success), reverse=True):
        if s is None or s < level:
            break
        best = w
    return best


# ---------- data ----------

def detector_plate_widths(cfg_path: str, analysis: Path, conf: float):
    from analyze_detector import load_split, per_class_matches
    cfg = load_config(cfg_path)
    work = resolve(cfg["out_root"]) / "work" / cfg["package"]["name"]
    p = cfg["classes"].index("plate")
    out = {}
    for split in ("val", "test"):
        ims, _ = load_split(cfg, work, split, analysis)
        m = per_class_matches(ims, len(cfg["classes"]))[p]
        out[split] = {"w": m["gt_w"], "hit": m["gt_conf"] >= conf,
                      "videos": sorted({im["video"] for im in ims}), "frame_w": {im["size"][0] for im in ims}}
    return cfg, out


def ridesafe_track_widths(cfg: dict, videos: list[str]) -> dict:
    ann = resolve(cfg["out_root"]) / "interim" / "ridesafe" / "videos"
    tracks = defaultdict(list)
    n_plates = 0
    for v in videos:
        a = json.loads(require_file(ann / f"{v}.json", "RideSafe annotation").read_text(encoding="utf-8"))
        for objs in a["frames"].values():
            n_plates += sum(o["c"] == "plate" for o in objs)
            for t, w in link_plates_to_motorcycles(objs):
                tracks[(v, t)].append(w)
    return {"tracks": tracks, "n_plates": n_plates}


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True, help="ml/configs/ocr.yaml")
    ap.add_argument("--reads", nargs="+", required=True, help="eval_ocr.py output folders (size sweep)")
    ap.add_argument("--plot", nargs="*", default=None, metavar="SET/PREP",
                    help="curves to plot per set, e.g. rodosol/enhance tr250/none (default: the 'none' runs)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    rc, ev = cfg["report"], cfg["eval"]
    widths = sorted(int(w) for w in ev["widths"])
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)

    dcfg, det = detector_plate_widths(rc["detector_config"], resolve(rc["detector_analysis"]), float(rc["detector_conf"]))
    pooled_w = np.concatenate([det[s]["w"] for s in det])
    pooled_hit = np.concatenate([det[s]["hit"] for s in det])
    detector = {s: recall_in_bins(det[s]["w"], det[s]["hit"], [0] + widths) for s in det}
    detector["val+test"] = recall_in_bins(pooled_w, pooled_hit, [0] + widths)
    det_at = {b["from"]: b["recall"] for b in detector["val+test"]}

    ridesafe = {}
    for s in det:
        rt = ridesafe_track_widths(dcfg, det[s]["videos"])
        mx = np.array([max(x) for x in rt["tracks"].values()])
        ridesafe[s] = {
            "frame_width_px": sorted(det[s]["frame_w"]), "videos": len(det[s]["videos"]),
            "plates": rt["n_plates"], "motorcycles_with_plate": len(mx),
            "max_width_pct": dict(zip(["p10", "p25", "p50", "p75", "p90"],
                                      np.percentile(mx, [10, 25, 50, 75, 90]).round(1).tolist())),
            "share_at_or_above": {str(w): {"max": round(float((mx >= w).mean()), 4),
                                           f"in_{rc['min_frames']}_frames": round(float(np.mean(
                                               [sum(x >= w for x in v) >= rc["min_frames"] for v in rt["tracks"].values()])), 4)}
                                  for w in widths}}

    ocr = {}
    for d in args.reads:
        run = json.loads((resolve(d) / "run.json").read_text(encoding="utf-8"))
        reads = [json.loads(l) for l in (resolve(d) / "reads.jsonl").open(encoding="utf-8")]
        prep = run["eval"]["preprocess"]
        if run["args"].get("lines", "joint") != "joint":
            prep = f'{run["args"]["lines"]}+{prep}'

        for name in sorted({r["set"] for r in reads}):
            rs = [r for r in reads if r["set"] == name]
            field = "corrected" if name == "tr250" else "raw"
            curve = exact_by_width(rs, field, int(ev["bootstrap"]), int(ev["seed"]))
            sysc = {str(w): (round(det_at[w] * curve[str(w)]["exact"], 4) if str(w) in curve else None) for w in widths}
            ocr[f"{name}/{prep}"] = {
                "field": field, "curve": curve, "system": sysc,
                "min_reliable_width": {str(l): min_reliable_width(widths, [sysc[str(w)] for w in widths], l)
                                       for l in rc["reliable_levels"]},
                "ocr_min_reliable_width": {str(l): min_reliable_width(
                    widths, [curve[str(w)]["exact"] if str(w) in curve else None for w in widths], l)
                    for l in rc["reliable_levels"]}}
            if name == "tr250":
                ocr[f"{name}/{prep}"]["curve_raw"] = exact_by_width(rs, "raw", int(ev["bootstrap"]), int(ev["seed"]))

    res = {"script_version": __version__, "detector_conf": rc["detector_conf"], "widths": widths,
           "detector_recall_by_width": detector, "ridesafe_plate_width": ridesafe, "ocr": ocr}
    (out / "plate_width.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    plot(res, out / "plate_width.png", args.plot)
    print(json.dumps({k: {"orig": v["curve"].get("orig"), "min_reliable": v["min_reliable_width"]} for k, v in ocr.items()}, indent=1))


def plot(res: dict, path: Path, chosen: list[str] | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#1f1f1f", "#6b6b6b", "#e6e6e6"
    c_ocr, c_det, c_sys = "#257de0", "#f47230", "#00b894"  # categorical slots 1-3 (validated default palette)
    sets = [("rodosol", "RodoSol motorcycle (two lines)"), ("tr250", "TR250 car (one line)")]
    keys = {s: next((k for k in (chosen or []) if k.startswith(s + "/")),
                    next((k for k in res["ocr"] if k.startswith(s + "/") and k.endswith("/none")),
                         next((k for k in res["ocr"] if k.startswith(s + "/")), None))) for s, _ in sets}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    widths = res["widths"]
    det = [next(b["recall"] for b in res["detector_recall_by_width"]["val+test"] if b["from"] == w) for w in widths]
    for ax, (s, title) in zip(axes, sets):
        k = keys[s]
        ax.set_title(title, color=ink, fontsize=11, loc="left")
        ax.grid(axis="y", color=grid, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(ink2)
        ax.tick_params(colors=ink2)
        ax.set_xticks(widths)
        ax.set_xlabel("plate width (px)", color=ink2)
        series = [("detector recall", det, c_det)]
        if k:
            o = res["ocr"][k]
            series.insert(0, ("OCR exact match", [o["curve"].get(str(w), {}).get("exact") for w in widths], c_ocr))
            series.append(("system (product)", [o["system"][str(w)] for w in widths], c_sys))
        for name, ys, c in series:
            pts = [(w, y) for w, y in zip(widths, ys) if y is not None]
            if not pts:
                continue
            ax.plot(*zip(*pts), color=c, lw=2, marker="o", ms=5, mec="white", mew=1.5, label=name)
        ax.set_xlim(widths[0] - 5, widths[-1] + 5)
        ax.set_ylim(0, 1.02)
    axes[0].set_ylabel("share", color=ink2)
    axes[1].legend(loc="center right", frameon=False, fontsize=8.5)
    fig.suptitle("Plate width vs OCR success and detector recall (single crop, CPU PP-OCRv6 small)",
                 x=0.01, ha="left", color=ink, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")


if __name__ == "__main__":
    main()
