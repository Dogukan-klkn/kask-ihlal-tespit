"""Plates of violations on recorded video: seen or not, crops, width, status (PLAN F9, A7).

The cached detections and the real frames go through the edge's CameraPipeline, so crops are kept and ranked
by the edge's own code; they are read by the edge's PaddleOCR reader and consensus. The plates in the videos are
not Turkish: the text cannot be scored, but a READ result is a wrong read by definition (stress test). For that
test every tracked vehicle with a plate is read, not only the violating ones.
Plate texts may be personal data: only counts are printed; the output file stays in the git-ignored work folder
and holds no text.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/plate_status.py --config ml/configs/system_eval.yaml --run ridesafe_tune --fps 15
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_system import edge_config, load_config, load_run, resolve  # noqa: E402
from replay_edge import helmet_frames, ridesafe_frames  # noqa: E402

__version__ = "1.0.0"
RULES = {"interim": {}, "0.45/0.5/3/0.70": {"window_seconds": 0.45, "min_positive_ratio": 0.5, "min_frames": 3,
                                            "no_helmet_mean_conf_min": 0.70}}
CHAR_MIN, AGREE = (0.0, 0.85, 0.90, 0.95), (1, 2, 3)


def read_status(reads: list, plate_seen: bool, o) -> tuple[str, dict]:
    """Edge status, and READ or not for every A6 threshold pair."""
    from app.ocr.consensus import READ, consensus
    grid = {f"{a}/{c:.2f}": consensus(reads, plate_seen, o.consensus_conf_min, c, a).status == READ
            for a in AGREE for c in CHAR_MIN}
    return consensus(reads, plate_seen, o.consensus_conf_min, o.char_conf_min, o.min_agreeing_reads).status, grid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--fps", type=float, required=True)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    from app.association import Detection
    from app.capture import Frame
    from app.ocr.crops import CropKeeper
    from app.ocr.worker import PaddlePlateReader
    from app.pipeline import CameraPipeline
    from app.rules.helmet_rule import HelmetRule
    cfg = load_config(args.config)
    logging.getLogger("app").setLevel(logging.ERROR)
    ecfgs = {}
    for name, dec in RULES.items():
        e = edge_config(cfg, args.fps, dec)
        # short pre-event buffer: only memory, the clip is not used here
        ecfgs[name] = e.model_copy(update={"evidence": e.evidence.model_copy(update={"buffer_seconds": 0.6})})
    ocfg = next(iter(ecfgs.values())).ocr
    reader = PaddlePlateReader(ocfg, resolve("edge") / ocfg.model_cache_dir)
    out, t0 = {"tracks": [], "violations": {n: [] for n in RULES}}, datetime(2026, 1, 1, tzinfo=timezone.utc)
    tmp = resolve(cfg["out"]) / "_tmp"
    for c, _ in load_run(cfg, args.run, args.fps)[:args.limit]:
        pipes = {n: CameraPipeline(e, [HelmetRule(e.decision)]) for n, e in ecfgs.items()}
        keepers: dict[int, CropKeeper] = {}
        jobs = {n: [] for n in RULES}
        split = args.run.split("_", 1)
        frames = (helmet_frames(cfg, c["source"], args.fps) if split[0] == "helmet"
                  else ridesafe_frames(cfg, c["source"], args.fps, tmp))
        for k, (fr, (f, _, im)) in enumerate(zip(c["frames"], frames, strict=True)):
            assert fr["f"] == f
            dets = [Detection(x, s, tuple(b), tid) for x, s, b, tid in fr["d"]]
            for n, p in pipes.items():
                jobs[n] += p.process(Frame(k, fr["t"], t0 + timedelta(seconds=fr["t"]), im), dets)
            for tid, g in next(iter(pipes.values())).last_groups.items():
                if g.plates:
                    b = max(g.plates, key=lambda d: d.conf)
                    keepers.setdefault(tid, CropKeeper(ocfg.best_n_crops)).add(k, im, b.box, b.conf)
        cache: dict = {}

        def read(crops):
            rs = []
            for cr in crops:
                key = (cr.frame_idx, cr.image.shape, cr.image.tobytes()[:64])
                if key not in cache:
                    cache[key] = reader.read(cr.image)
                rs.append(cache[key])
            return rs
        for n, p in pipes.items():
            for j in jobs[n] + p.flush():
                st, grid = read_status(read(j.crops), j.plate_seen, ocfg)
                out["violations"][n].append({"source": c["source"], "track": j.event.result.track_id, "status": st, "crops": len(j.crops),
                                             "widths": [x.width for x in j.crops], "read": grid})
        for tid, kp in keepers.items():
            crops = kp.best()
            rs = read(crops)
            st, grid = read_status(rs, True, ocfg)
            out["tracks"].append({"source": c["source"], "track": tid, "status": st, "widths": [x.width for x in crops],
                                  "valid_reads": sum(r.chars is not None for r in rs), "read": grid})
        print(c["source"], "tracks with plate", len(keepers), {n: len(v) for n, v in out["violations"].items()}, flush=True)
    path = resolve(cfg["out"]) / f"plates_{args.run}_{args.fps:g}fps.json"
    path.write_text(json.dumps({"script_version": __version__, **out}), encoding="utf-8")

    def show(name: str, rows: list[dict]) -> None:
        if not rows:
            print(name, 0)
            return
        w = [max(r["widths"], default=0) for r in rows]
        print(name, len(rows), dict(Counter(r["status"] for r in rows)), "| widest crop >= 90 px", sum(v >= 90 for v in w),
              ">= 55 px", sum(v >= 55 for v in w), "| >= 2 crops", sum(len(r["widths"]) >= 2 for r in rows),
              "| READ by agree/char:", {k: sum(r["read"][k] for r in rows) for k in rows[0]["read"]})
    show("tracks with a plate", out["tracks"])
    for n, rows in out["violations"].items():
        show(f"violations {n}", rows)


if __name__ == "__main__":
    main()
