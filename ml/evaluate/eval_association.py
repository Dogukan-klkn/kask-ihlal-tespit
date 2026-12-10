"""Head -> motorcycle association accuracy of edge/app/association.py on RideSafe-400 labels.

RideSafe labels link riders to motorcycles (association_id == motor_track_id) but heads carry
no link. A reference motorcycle per head track is therefore derived from two independent
signals:
  * order:    annotators entered each motorcycle's riders and heads one after another, so the
              nearest preceding rider/motorcycle track id gives the head's motorcycle;
  * geometry: the motorcycle of the labelled rider box that contains the head centre in most
              of the head's frames (track-level majority).
Reference A keeps heads where both agree (main metric); reference B uses geometry alone.

The association rules run per frame on the *labelled* boxes, so the result measures the
association logic, not the detector.

Usage (repo root):
  python ml/evaluate/eval_association.py --split val
  python ml/evaluate/eval_association.py --split val --overlap 0.1 0.2 0.3
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "edge"))

from app.association import Detection, associate  # noqa: E402
from app.config import load_config  # noqa: E402

HEADS = ("helmet", "no_helmet")


def fail(msg: str) -> None:
    sys.exit(f"error: {msg}")


def head_references(video: dict) -> tuple[dict, dict]:
    """Return ({head_track: motor_id} for reference A, same for reference B)."""
    tracks: dict[int, tuple[str, str | None]] = {}
    for objs in video["frames"].values():
        for o in objs:
            tracks.setdefault(o["t"], (o["c"], o.get("a")))
    ids = sorted(tracks)
    order_ref = {}
    for i, t in enumerate(ids):
        if tracks[t][0] in HEADS:
            prev = next((p for p in reversed(ids[:i]) if tracks[p][0] in ("rider", "motorcycle")), None)
            if prev is not None and tracks[prev][1] not in (None, "-1"):
                order_ref[t] = tracks[prev][1]
    votes: dict[int, Counter] = defaultdict(Counter)
    for objs in video["frames"].values():
        riders = [o for o in objs if o["c"] == "rider" and o.get("a") not in (None, "-1")]
        for o in objs:
            if o["c"] in HEADS:
                cx, cy = (o["b"][0] + o["b"][2]) / 2, (o["b"][1] + o["b"][3]) / 2
                for a in {r["a"] for r in riders
                          if r["b"][0] <= cx <= r["b"][2] and r["b"][1] <= cy <= r["b"][3]}:
                    votes[o["t"]][a] += 1
    # Majority motor; ties go to the smallest id so the reference is deterministic.
    geo_ref = {t: min(v, key=lambda a: (-v[a], a)) for t, v in votes.items() if v}
    ref_a = {t: m for t, m in geo_ref.items() if order_ref.get(t) == m}
    return ref_a, geo_ref


def evaluate(videos: list[dict], assoc_cfg) -> dict:
    res = {name: Counter() for name in ("A", "B")}
    for video in videos:
        refs = dict(zip(("A", "B"), head_references(video)))
        for objs in video["frames"].values():
            dets, head_of = [], {}
            for o in objs:
                if o["c"] == "plate":
                    continue
                d = Detection(o["c"], 1.0, tuple(o["b"]),
                              o["t"] if o["c"] in ("motorcycle", "bicycle", "rider") else None)
                dets.append(d)
                if o["c"] in HEADS:
                    head_of[id(d)] = o["t"]
            motor_id = {o["t"]: o.get("a") for o in objs if o["c"] in ("motorcycle", "bicycle")}
            assigned = {}
            for tid, g in associate(dets, assoc_cfg).items():
                for h in g.heads:
                    assigned[head_of[id(h)]] = motor_id.get(tid)
            for o in objs:
                if o["c"] not in HEADS:
                    continue
                for name, ref in refs.items():
                    if o["t"] not in ref:
                        continue
                    got = assigned.get(o["t"])
                    res[name]["correct" if got == ref[o["t"]] else ("unassigned" if got is None else "wrong")] += 1
    return {name: {**c, "total": sum(c.values()),
                   "accuracy": round(c["correct"] / max(1, sum(c.values())), 4)} for name, c in res.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--interim", default="ml/datasets/interim/ridesafe/videos")
    ap.add_argument("--split-file", default="ml/configs/ridesafe_split.json")
    ap.add_argument("--split", default="val", choices=["train", "val", "test"])
    ap.add_argument("--config", default="edge/config/cam01.yaml")
    ap.add_argument("--overlap", type=float, nargs="*", help="rider_motor_overlap_min values to sweep")
    ap.add_argument("--out", help="optional JSON report path")
    args = ap.parse_args()

    interim, split_file, config = (REPO / p for p in (args.interim, args.split_file, args.config))
    if not interim.is_dir():
        fail(f"interim RideSafe folder not found: {interim} (run ml/scripts/convert_ridesafe.py)")
    if not split_file.is_file():
        fail(f"split file not found: {split_file}")
    env = {**os.environ}
    env.setdefault("CAM01_API_KEY", "unused")
    env.setdefault("CAM02_API_KEY", "unused")
    cfg = load_config(config, env=env)

    split = json.loads(split_file.read_text(encoding="utf-8"))
    names = sorted(v for v, info in split["videos"].items() if info["split"] == args.split)
    missing = [n for n in names if not (interim / f"{n}.json").is_file()]
    if missing:
        fail(f"{len(missing)} {args.split} videos missing in {interim}, e.g. {missing[0]}")
    videos = [json.loads((interim / f"{n}.json").read_text(encoding="utf-8")) for n in names]

    values = args.overlap or [cfg.association.rider_motor_overlap_min]
    report = {"split": args.split, "videos": len(videos), "config": args.config,
              "association": cfg.association.model_dump(), "results": {}}
    print(f"{args.split}: {len(videos)} videos")
    print("overlap_min | ref | accuracy | correct | wrong | unassigned | head-frames")
    for v in values:
        r = evaluate(videos, cfg.association.model_copy(update={"rider_motor_overlap_min": v}))
        report["results"][str(v)] = r
        for name in ("A", "B"):
            c = r[name]
            print(f"{v:11.2f} | {name:3s} | {c['accuracy']:8.4f} | {c.get('correct', 0):7d} | "
                  f"{c.get('wrong', 0):5d} | {c.get('unassigned', 0):10d} | {c['total']}")
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
