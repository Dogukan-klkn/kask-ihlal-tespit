"""Decision settings on recorded video: rule grid (A3), rider-motorcycle overlap (A4). PLAN F9 stop 2.

Every setting runs through the edge's own rule on the same cached detections; counts are kept per clip / video so
that intervals and paired differences can be computed later. Tune splits only.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/sweep_rules.py --config ml/configs/system_eval.yaml --what rules overlap
"""
from __future__ import annotations

import argparse
import json
import sys
from itertools import product
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_system import decide, edge_config, load_config, load_run, prepare, resolve, score_source  # noqa: E402

__version__ = "1.0.0"


def rule_grid(rc: dict) -> list[dict]:
    """Single frame rules, then every window x ratio x min frames x mean confidence."""
    keys = ("window_seconds", "min_positive_ratio", "min_frames", "no_helmet_mean_conf_min")
    single = [dict(zip(keys, (0.001, 0.5, 1, c))) for c in rc["no_helmet_mean_conf_min"]]
    return single + [dict(zip(keys, v)) for v in product(*(rc[k] for k in keys))]


def condition(args: tuple) -> list[dict]:
    cfg, (run, fps), settings = args
    data, out, preps = load_run(cfg, run, fps), [], {}
    for dec, assoc in settings:
        ecfg = edge_config(cfg, fps, dec, assoc)
        key = json.dumps(assoc, sort_keys=True)
        if key not in preps:
            preps = {key: [prepare(c, ecfg) for c, _ in data]}
        per = [score_source(c, u, ecfg, cfg, prep, decide(c, prep, ecfg), reasons_too=False)[0]["groups"]
               for (c, u), prep in zip(data, preps[key])]
        out.append({"run": run, "fps": fps, "decision": dec, "association": assoc, "per_source": per})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--what", nargs="+", default=["rules", "overlap"], choices=["rules", "overlap"])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    cfg = load_config(args.config)
    for what in args.what:
        settings = ([(d, {}) for d in rule_grid(cfg["rules"])] if what == "rules"
                    else [({"window_seconds": 1.0, "min_positive_ratio": 0.5, "min_frames": 3}, {"rider_motor_overlap_min": o}) for o in cfg["overlap"]]
                    + [({}, {"rider_motor_overlap_min": o}) for o in cfg["overlap"]])
        jobs = [(cfg, tuple(c), settings) for c in cfg["rules"]["conditions"]]
        with Pool(args.workers) as pool:
            res = [r for part in pool.imap(condition, jobs) for r in part]
        path = resolve(cfg["out"]) / f"sweep_{what}.json"
        path.write_text(json.dumps({"script_version": __version__, "results": res}), encoding="utf-8")
        print(f"{what}: {len(res)} runs -> {path}", flush=True)


if __name__ == "__main__":
    main()
