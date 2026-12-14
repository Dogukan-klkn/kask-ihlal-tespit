"""Track-level simulation of the temporal helmet rule on real detector output (M1, PROJE.md 6.5).

Setting (what is and is not measured):
  * frames: every annotated RideSafe frame of the split's videos (CVAT step 5 -> 5 FPS);
  * heads (helmet / no_helmet): the DETECTOR's predictions (predict_cache.py, preds_videos_<split>.npz);
  * motorcycles and riders: the LABELLED boxes and track ids (oracle tracking and vehicle detection),
    associated with the edge's own `associate()` (edge/app/association.py, edge/config/cam01.yaml);
  So the result isolates "detector heads + association + temporal rule"; tracker and vehicle
  detection errors are measured later in F9.

Ground truth per motorcycle (RideSafe motor id): head tracks are linked to motorcycles by geometry
(eval_association.head_references, reference B). A motorcycle is
  positive  if at least one linked head track is no_helmet,
  negative  if it has linked heads and all are helmet,
  no-head   if no head is linked (far / occluded / parked) -> only false alarms are counted.
"near" = the motorcycle's largest linked head is >= --near-px pixels high (original frame).

Rules compared (each fires at most once per track; mean = mean of the per-frame max no_helmet conf
over the positive frames in the window, as in edge/app/rules/helmet_rule.py):
  frames W/K   : last W seen frames, >= K positive frames            (current rule, decision 3)
  seconds S/r  : n = seen frames within the last S seconds; fires when >= max(min_frames, ceil(r * n))
                 of them are positive                                 (proposal, user decides)

Run from the repo root with the EDGE venv (it imports edge/app):
  edge\\.venv\\Scripts\\python ml/evaluate/simulate_decision.py --split val
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FPS_SOURCE = 25.0     # RideSafe videos

__version__ = "1.0.0"


# ----------------------------------------------------------------------------- rules (pure)
@dataclass(frozen=True)
class FrameRule:
    window: int
    k: int
    mean_min: float

    @property
    def name(self) -> str:
        return f"frames W={self.window} K={self.k}"

    def fires(self, times: list[float], confs: list[float | None]) -> bool:
        """confs[i] = max no_helmet conf of seen frame i, None when the frame has no no_helmet head."""
        if len(confs) < self.window:
            return False
        win = [c for c in confs[-self.window:] if c is not None]
        return len(win) >= self.k and sum(win) / len(win) >= self.mean_min


@dataclass(frozen=True)
class SecondsRule:
    seconds: float
    ratio: float
    min_frames: int
    mean_min: float

    @property
    def name(self) -> str:
        return f"seconds S={self.seconds:g} r={self.ratio:g} min={self.min_frames}"

    def fires(self, times: list[float], confs: list[float | None]) -> bool:
        if not times:
            return False
        t_now = times[-1]
        # seen frames in the last S seconds (S * fps frames at a constant frame rate)
        idx = [i for i, t in enumerate(times) if t_now - t < self.seconds - 1e-9]
        win = [confs[i] for i in idx if confs[i] is not None]
        need = max(self.min_frames, math.ceil(self.ratio * len(idx) - 1e-9))
        return len(win) >= need and sum(win) / len(win) >= self.mean_min


def first_fire(rule, times: list[float], confs: list[float | None]) -> float | None:
    """Time of the first frame at which the rule fires (sequence evaluated online)."""
    for i in range(len(times)):
        if rule.fires(times[: i + 1], confs[: i + 1]):
            return times[i]
    return None


# ----------------------------------------------------------------------------- data
def load_preds(path: Path):
    import numpy as np

    z = np.load(path)
    items = json.loads(str(z["items"]))
    meta = json.loads(str(z["meta"]))
    by_item = defaultdict(list)
    for it, c, s, b in zip(z["item"].tolist(), z["cls"].tolist(), z["conf"].tolist(), z["box"].tolist()):
        by_item[it].append((meta["names"][c], s, tuple(b)))
    return {(v, f): by_item.get(i, []) for i, (v, f) in enumerate(items)}, meta


def build_tracks(video: dict, preds: dict, assoc_cfg, head_conf: float, head_refs: dict):
    """Per labelled motorcycle track: seen times and per-frame max no_helmet conf of its assigned heads."""
    from app.association import Detection, associate

    vname = video["video"]
    tracks = defaultdict(lambda: {"times": [], "confs": [], "motor": None, "heads_px": []})
    for f_str, objs in sorted(video["frames"].items(), key=lambda kv: int(kv[0])):
        f = int(f_str)
        if (vname, f) not in preds:
            continue
        dets = []
        for o in objs:
            if o["c"] in ("motorcycle", "rider"):
                dets.append(Detection(o["c"], 1.0, tuple(o["b"]), o["t"]))
        for cls, conf, box in preds[(vname, f)]:
            if cls in ("helmet", "no_helmet") and conf >= head_conf:
                dets.append(Detection(cls, conf, box))
        groups = associate(dets, assoc_cfg)
        motor_of = {o["t"]: o.get("a") for o in objs if o["c"] == "motorcycle"}
        for o in objs:
            if o["c"] != "motorcycle":
                continue
            g = groups.get(o["t"])
            nh = [h.conf for h in (g.heads if g else []) if h.cls == "no_helmet"]
            tr = tracks[o["t"]]
            tr["motor"] = motor_of[o["t"]]
            tr["times"].append(f / FPS_SOURCE)
            tr["confs"].append(max(nh) if nh else None)
        track_of_motor = {m: t for t, m in motor_of.items() if m not in (None, "-1")}
        for o in objs:   # GT head sizes per motor (for the "near" subset)
            if o["c"] in ("helmet", "no_helmet") and o["t"] in head_refs and head_refs[o["t"]] in track_of_motor:
                tracks[track_of_motor[head_refs[o["t"]]]]["heads_px"].append(o["b"][3] - o["b"][1])
    return tracks


def gt_labels(video: dict, head_refs: dict) -> dict[str, str]:
    label_of_track = {}
    for objs in video["frames"].values():
        for o in objs:
            if o["c"] in ("helmet", "no_helmet"):
                label_of_track[o["t"]] = o["c"]
    per_motor = defaultdict(set)
    for t, m in head_refs.items():
        per_motor[m].add(label_of_track[t])
    return {m: ("positive" if "no_helmet" in s else "negative") for m, s in per_motor.items()}


def evaluate(units: list[dict], rule) -> dict:
    tp = fn = fp_neg = tn = fp_nohead = 0
    delays = []
    for u in units:
        t_fire = first_fire(rule, u["times"], u["confs"])
        if u["gt"] == "positive":
            if t_fire is None:
                fn += 1
            else:
                tp += 1
                delays.append(t_fire - u["times"][0])
        elif u["gt"] == "negative":
            fp_neg += t_fire is not None
            tn += t_fire is None
        else:
            fp_nohead += t_fire is not None
    n_pos, n_neg = tp + fn, fp_neg + tn
    fired = tp + fp_neg + fp_nohead
    return {"rule": rule.name, "positives": n_pos, "negatives": n_neg,
            "no_head_units": sum(u["gt"] == "no-head" for u in units),
            "tp": tp, "fn": fn, "fp_negative": fp_neg, "fp_no_head": fp_nohead,
            "recall": round(tp / n_pos, 4) if n_pos else None,
            "precision": round(tp / fired, 4) if fired else None,
            "false_alarm_rate_negatives": round(fp_neg / n_neg, 4) if n_neg else None,
            "median_delay_s": round(sorted(delays)[len(delays) // 2], 2) if delays else None}


def default_rules(mean_min: float) -> list:
    rules = [FrameRule(1, 1, mean_min)]
    rules += [FrameRule(w, k, mean_min) for w, k in ((3, 2), (3, 3), (5, 3), (5, 4), (7, 5), (7, 4), (7, 3), (10, 5))]
    rules += [SecondsRule(s, r, m, mean_min) for s in (0.6, 1.0, 1.4, 2.0) for r in (0.4, 0.5, 0.7) for m in (2, 3)]
    return rules


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", default="val", choices=["val", "test"])
    ap.add_argument("--analysis", default="ml/datasets/work/analysis/yolo26s-helmet6-v1")
    ap.add_argument("--edge-config", default="edge/config/cam01.yaml")
    ap.add_argument("--angles", default="ml/configs/ridesafe_test_angles.csv", help="view angles of the test videos")
    ap.add_argument("--head-conf", type=float, nargs="*", default=[0.25])
    ap.add_argument("--mean-min", type=float, nargs="*", default=[0.6])
    ap.add_argument("--near-px", type=float, default=32.0)
    ap.add_argument("--min-seen-frames", type=int, default=3, help="drop motorcycles seen in fewer frames")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    sys.path.insert(0, str(REPO / "edge"))
    sys.path.insert(0, str(REPO / "ml" / "evaluate"))
    from app.config import load_config
    from eval_association import head_references

    env = {**os.environ}
    env.setdefault("CAM01_API_KEY", "unused")
    env.setdefault("CAM02_API_KEY", "unused")
    ecfg = load_config(REPO / args.edge_config, env=env)
    analysis = REPO / args.analysis
    preds, meta = load_preds(analysis / f"preds_videos_{args.split}.npz")
    names = sorted({v for v, _ in preds})
    interim = REPO / "ml/datasets/interim/ridesafe/videos"
    videos = [json.loads((interim / f"{n}.json").read_text(encoding="utf-8")) for n in names]
    angles = {}
    if args.split == "test":
        import csv
        with open(REPO / args.angles, encoding="utf-8", newline="") as f:
            angles = {r["video"]: r["angle"].strip() for r in csv.DictReader(f)}
        if missing := set(names) - set(angles):
            raise SystemExit(f"{args.angles} has no angle for {sorted(missing)}")

    report = {"script_version": __version__, "split": args.split, "videos": len(videos),
              "fps_simulated": FPS_SOURCE / videos[0]["step"], "model": meta["model"],
              "association": ecfg.association.model_dump(), "near_px": args.near_px,
              "min_seen_frames": args.min_seen_frames, "results": []}
    for head_conf in args.head_conf:
        units = []
        for v in videos:
            _, refs_b = head_references(v)
            gts = gt_labels(v, refs_b)
            for t, tr in build_tracks(v, preds, ecfg.association, head_conf, refs_b).items():
                if len(tr["times"]) < args.min_seen_frames:
                    continue
                gt = gts.get(tr["motor"], "no-head")
                units.append({"video": v["video"], "track": t, "gt": gt, "times": tr["times"],
                              "confs": tr["confs"], "near": bool(tr["heads_px"]) and max(tr["heads_px"]) >= args.near_px,
                              "rear": angles.get(v["video"]) == "rear"})
        subsets = {"all": units, "near": [u for u in units if u["near"] or u["gt"] == "no-head"]}
        if angles:
            subsets["rear"] = [u for u in units if u["rear"]]
            subsets["rear_near"] = [u for u in subsets["near"] if u["rear"]]
        for mean_min in args.mean_min:
            for rule in default_rules(mean_min):
                for sname, su in subsets.items():
                    r = evaluate(su, rule)
                    r.update(subset=sname, head_conf=head_conf, mean_min=mean_min)
                    report["results"].append(r)
        print(f"head_conf={head_conf}: {len(units)} motorcycle tracks "
              f"({sum(u['gt'] == 'positive' for u in units)} pos, {sum(u['gt'] == 'negative' for u in units)} neg)")

    out = Path(args.out) if args.out else analysis / f"decision_sim_{args.split}.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    for r in report["results"]:
        if r["subset"] in ("all", "near") and r["head_conf"] == args.head_conf[0] and r["mean_min"] == args.mean_min[0]:
            print(f"{r['subset']:5s} {r['rule']:32s} R={r['recall']} P={r['precision']} "
                  f"FA(neg)={r['false_alarm_rate_negatives']} FP(no-head)={r['fp_no_head']} delay={r['median_delay_s']}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
