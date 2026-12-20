"""Final system result on the test splits with the chosen settings (PLAN F9, decisions 91-95). Run once.

Settings and runs come from `final` in the config. Every rate, the count accuracy and the plate side results are
printed with 95% intervals (clips / videos resampled). RideSafe is also split by camera angle.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/final_eval.py --config ml/configs/system_eval.yaml
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_system import (bootstrap, decide, drop_repeats, edge_config, final_counts, load_config, load_run,  # noqa: E402
                         prepare, rates, resolve, score_source, totals)

__version__ = "1.0.0"


def final_events(cache: dict, prep: dict, ecfg, fc: dict) -> list[dict]:
    """Violations with the chosen rule, repeat prevention and counting."""
    r = fc["repeats"]
    ev = drop_repeats(decide(cache, prep, ecfg), prep["tracks"], r["gap_seconds"], r["distance"], r["size_ratio"])
    for e in ev:
        e["riders"], e["violators"] = final_counts(prep["tracks"][e["track"]], e["t"], ecfg.decision.window_seconds, fc["head_merge_iou"])
    return ev


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--runs", nargs="+", default=None, help="run:fps pairs instead of final.runs (tune splits for a check)")
    ap.add_argument("--out", default="final")
    args = ap.parse_args()
    cfg = load_config(args.config)
    fc, b = cfg["final"], cfg["bootstrap"]
    runs = [(r.split(":")[0], float(r.split(":")[1])) for r in args.runs] if args.runs else [tuple(r) for r in fc["runs"]]
    angle = {r["video"]: r["angle"] for r in csv.DictReader(open(resolve(cfg["ridesafe"]["angles"]), encoding="utf-8"))}
    out = {"script_version": __version__, "final": fc, "runs": {}}
    for run, fps in runs:
        ecfg = edge_config(cfg, fps, fc["decision"], fc["association"])
        src, rows, reasons, frames = {}, [], Counter(), 0
        for c, u in load_run(cfg, run, fps):
            p = prepare(c, ecfg)
            s, r = score_source(c, u, ecfg, cfg, p, final_events(c, p, ecfg, fc))
            src[c["source"]] = s["groups"]
            reasons.update(s["reasons"])
            rows += r
            frames += len(c["frames"])
        res = {"sources": len(src), "frames": frames, "missed_reasons": dict(reasons.most_common())}
        parts = {g: [v[g] for v in src.values()] for g in ("all", "visible", "near")}
        if run.startswith("ridesafe_test"):
            for a in ("rear", "mixed", "front"):
                parts[a] = [v["all"] for k, v in src.items() if angle[k] == a]
        print(f"== {run} {fps:g} FPS, {len(src)} sources")
        for g, v in parts.items():
            t = totals(v)
            res[g] = {**t, **rates(t), "ci95": bootstrap(v, int(b["n"]), int(b["seed"]))}
            print("  ", g, json.dumps(res[g]))
        print("   missed:", res["missed_reasons"])
        out["runs"][f"{run} {fps:g}"] = {**res, "events": rows}
    (resolve(cfg["out"]) / f"{args.out}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
