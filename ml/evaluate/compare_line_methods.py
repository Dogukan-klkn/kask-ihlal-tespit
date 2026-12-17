"""Two-line plate reading options on RodoSol (PLAN F8, user request after decision 70).

Methods (eval_ocr.py --lines): joint (OCR pipeline on the whole crop, lines merged with the decision-70
rule), split_fixed (fixed bands, recognition only per line), split_det (detected lines, fixed-band
fallback). Each with preprocess none / enhance, and "cond": enhance only for plates at least T px wide.
T is chosen on RodoSol val (pooled exact match over all sweep widths) and reported on test, also on
TR250 (joint only). Baseline: joint + none. Reports exact match, fixed/broken vs baseline per width,
and mean OCR time per crop.

Writes line_methods.json in --out.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))
sys.path.insert(0, str(REPO / "edge"))

from common import load_config, resolve  # noqa: E402

__version__ = "1.1.0"
INF = 10 ** 9
# RodoSol motorcycle layouts (L letter, D digit): Brazilian AAA9999, Mercosur AAA9A99.
BR_ZONES = {"Brazilian": "LLLDDDD", "Mercosur": "LLLDLDD"}


# ---------- pure helpers (unit tested) ----------

def br_correct(text: str, layout: str) -> str:
    """Brazilian analogue of the edge position correction (7.5): with the edge's own look-alike maps,
    a letter in a digit zone becomes a digit and vice versa. Other lengths are left as read."""
    from app.ocr.plate_format import TO_DIGIT, TO_LETTER
    zones = BR_ZONES.get(layout)
    if not zones or len(text) != len(zones):
        return text
    return "".join(TO_DIGIT.get(c, c) if z == "D" and c.isalpha() else TO_LETTER.get(c, c) if z == "L" and c.isdigit() else c
                   for c, z in zip(text, zones))


def eff_width(r: dict) -> int:
    """Plate width the OCR sees: the sweep width, or the source crop width for 'orig'."""
    return int(r["src_width"]) if r["width"] == "orig" else int(r["width"])


def mix(none: dict, enh: dict, t: int) -> dict:
    """Per (id, width): the enhance read when the effective width is >= t, else the none read."""
    return {k: (enh[k] if k in enh and eff_width(none[k]) >= t else none[k]) for k in none}


def exact(reads: dict, keys) -> float:
    keys = list(keys)
    return float(np.mean([reads[k]["hit"] for k in keys])) if keys else float("nan")


def choose_threshold(none: dict, enh: dict, candidates: list[int]) -> tuple[int, dict]:
    """Threshold with the best pooled exact match (ties -> larger t, i.e. less enhancement)."""
    scores = {t: exact(mix(none, enh, t), none) for t in candidates}
    best = max(candidates, key=lambda t: (round(scores[t], 6), t))
    return best, scores


def compare(base: dict, new: dict) -> dict:
    keys = [k for k in base if k in new]
    b = np.array([base[k]["hit"] for k in keys]); n = np.array([new[k]["hit"] for k in keys])
    return {"n": len(keys), "exact_base": round(float(b.mean()), 4), "exact": round(float(n.mean()), 4),
            "fixed": int((~b & n).sum()), "broken": int((b & ~n).sum())}


# ---------- data ----------

def load(folder: Path, overlap: float, strip: float, field: str = "raw", correct: bool = False) -> dict:
    from merge_options import OcrBox, drop_small_lines, merge_overlap
    out = {}
    for line in (folder / "reads.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r.get("lines", "joint") == "joint" and r["set"] == "rodosol":
            boxes = drop_small_lines([OcrBox(t, c, tuple(b)) for t, c, b, _ in r["ocr"]], strip)
            pred = merge_overlap(boxes, overlap)
        else:
            pred = r.get(field) or ""
        if correct and r["set"] == "rodosol":
            pred = br_correct(pred, r["layout"])
        out[(r["set"], r["id"], str(r["width"]))] = {"width": r["width"], "src_width": r["src_width"],
                                                     "hit": pred in r["truths"], "ms": r.get("ms")}
    return out


def by_width(base: dict, new: dict) -> dict:
    ws = sorted({str(v["width"]) for v in base.values()}, key=lambda w: (w != "orig", int(w) if w.isdigit() else 0))
    res = {w: compare({k: v for k, v in base.items() if k[2] == w}, new) for w in ws}
    res["all"] = compare(base, new)
    return res


def mean_ms(*runs: dict) -> float | None:
    v = [r["ms"] for run in runs for r in run.values() if r["ms"] is not None]
    return round(float(np.mean(v)), 1) if v else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--runs", required=True, help="folder holding val_<method>_<prep> and test_<method>_<prep> runs")
    ap.add_argument("--test-joint", nargs=2, required=True, metavar=("NONE", "ENHANCE"),
                    help="joint test runs (RodoSol + TR250) with preprocess none and enhance")
    ap.add_argument("--format-correct", action="store_true",
                    help="RodoSol: apply the Brazilian analogue of the edge position correction before scoring")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    ov, strip = float(cfg["lines"]["overlap_min"]), float(cfg["eval"]["rodosol_strip_ratio"])
    cands = [0] + [int(w) for w in sorted(cfg["eval"]["widths"])] + [INF]
    root = resolve(args.runs)

    def get(split, method, prep):
        if split == "test" and method == "joint":
            return load(resolve(args.test_joint[0 if prep == "none" else 1]), ov, strip, correct=args.format_correct)
        return load(root / f"{split}_{method}_{prep}", ov, strip, correct=args.format_correct)

    res = {"script_version": __version__, "format_correct": args.format_correct, "threshold_candidates": cands, "methods": {}}
    base_test = {k: v for k, v in get("test", "joint", "none").items() if k[0] == "rodosol"}
    for method in ("joint", "split_fixed", "split_det"):
        vn, ve = get("val", method, "none"), get("val", method, "enhance")
        t, scores = choose_threshold(vn, ve, cands)
        tn_all, te_all = get("test", method, "none"), get("test", method, "enhance")
        tn = {k: v for k, v in tn_all.items() if k[0] == "rodosol"}
        te = {k: v for k, v in te_all.items() if k[0] == "rodosol"}
        entry = {"val_threshold_scores": {str(k): round(v, 4) for k, v in scores.items()}, "cond_threshold": t,
                 "ms_val": {"none": mean_ms(vn), "enhance": mean_ms(ve)}}
        for prep, reads in (("none", tn), ("enhance", te), ("cond", mix(tn, te, t))):
            entry[prep] = by_width(base_test, reads)
        if method == "joint":
            trn = {k: v for k, v in tn_all.items() if k[0] == "tr250"}
            tre = {k: v for k, v in te_all.items() if k[0] == "tr250"}
            entry["tr250"] = {"none": by_width(trn, trn)["all"], "enhance": by_width(trn, tre)["all"],
                              "cond": by_width(trn, mix(trn, tre, t))["all"], "cond_by_width": by_width(trn, mix(trn, tre, t))}
        res["methods"][method] = entry
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "line_methods.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for m, e in res["methods"].items():
        print(m, "T", e["cond_threshold"], "ms", e["ms_val"])
        for prep in ("none", "enhance", "cond"):
            print("  ", prep, e[prep]["all"], {w: e[prep][w]["exact"] for w in e[prep] if w != "all"})
        if "tr250" in e:
            print("   tr250", {k: e["tr250"][k] for k in ("none", "enhance", "cond")})


if __name__ == "__main__":
    main()
