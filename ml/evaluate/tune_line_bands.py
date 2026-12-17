"""Choose the fixed line bands of two-line plates (eval_ocr.py --lines split_fixed) on a tuning set.

Bands are [top, bottom] shares of the crop height for the upper and the lower line:
  upper = [top, mid + overlap], lower = [mid - overlap, bottom_end]
The grid comes from ocr.yaml -> lines.band_search. Each candidate cuts every crop (at its own size,
after eval.preprocess) and runs recognition only; the score is exact match:
  rodosol  raw reading (no Turkish correction), RodoSol val sample
  synth    with the edge's Turkish position correction (7.5), synthetic "tune" split
Writes band_search.json in --out. Run in ml/ocr/.venv.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))
sys.path.insert(0, str(REPO / "edge"))

from common import load_config, resolve  # noqa: E402
from eval_ocr import band_rects, make_line_models, padded_box, preprocess, rodosol_items, synth_items  # noqa: E402

__version__ = "1.0.0"


def candidate_bands(grid: dict) -> list[list[list[float]]]:
    out = []
    for top, mid, ov, end in itertools.product(grid["top"], grid["mid"], grid["overlap"], grid["bottom_end"]):
        if top < mid - ov and mid + ov < end:
            out.append([[round(top, 3), round(mid + ov, 3)], [round(mid - ov, 3), round(end, 3)]])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", required=True, choices=["rodosol", "synth"])
    ap.add_argument("--sample", type=int, default=600, help="RodoSol val plates (seeded)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    ev, lc = cfg["eval"], cfg["lines"]
    from app.ocr.plate_format import best_correction, normalize, text_of
    _, rec = make_line_models(cfg["engine"], lc)
    items = (rodosol_items(cfg, True, None, "val", args.sample, int(ev["seed"])) if args.set == "rodosol"
             else synth_items(cfg, "tune", None))
    crops = []
    for it in items:
        h, w = it["image"].shape[:2]
        x0, y0, x1, y1 = padded_box(*it["box"], 0.0, w, h)
        crops.append((preprocess(it["image"][y0:y1, x0:x1], ev["preprocess"], ev["enhance"]), it["truths"]))
    res = {}
    for bands in candidate_bands(lc["band_search"]):
        ok = 0
        for c, truths in crops:
            outs = rec.predict([c[y0:y1, x0:x1] for x0, y0, x1, y1 in band_rects(bands, c.shape[1], c.shape[0])])
            chars = normalize([(ch, float(o["rec_score"])) for o in outs for ch in o["rec_text"]])
            if args.set == "synth":
                cand = best_correction(chars)
                pred = cand.text if cand else ""
            else:
                pred = text_of(chars)
            ok += pred in truths
        res[json.dumps(bands)] = round(ok / len(crops), 4)
        print(bands, res[json.dumps(bands)], flush=True)
    best = max(res, key=res.get)
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "band_search.json").write_text(json.dumps({"script_version": __version__, "set": args.set, "n": len(crops),
                                                      "preprocess": ev["preprocess"], "best": json.loads(best),
                                                      "best_exact": res[best], "scores": res}, indent=1), encoding="utf-8")
    print("best", best, res[best])


if __name__ == "__main__":
    main()
