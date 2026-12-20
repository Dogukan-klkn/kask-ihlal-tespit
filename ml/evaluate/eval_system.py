"""System-level evaluation of the edge decision chain on recorded video (PROJE.md 15.2, PLAN F9).

Input: raw detections cached by replay_edge.py. The frames of the processing rate are tracked (tracking.py;
mode "vehicles" = decision 88) and go through the edge's own
CameraPipeline (association, track state, helmet rule, one violation per track); images are not needed for
decisions, so a blank frame stands in. Each violation is linked to a labelled motorcycle and scored.

Labelled motorcycles ("units"):
  helmet    every labelled track; violating if any rider has no helmet; rider and no-helmet counts known
  ridesafe  every motorcycle track; positive / negative from head tracks linked by geometry
            (eval_association reference B), "unknown" when no head is linked
Violation -> unit: the unit that overlaps the system track (IoU >= match.iou_min) in most frames of the last
match.lookback_seconds before the decision. HELMET boxes frame the motorcycle with its riders, so there the
system box is the union of vehicle and associated riders/heads.

Metrics: recall = violating units with a violation; false alarm rate = clean units with a violation;
precision = correct violations / all violations. A second violation for the same unit counts as a duplicate
(also in precision's denominator as neither correct nor false: reported separately). Violations on
unlabelled objects count as false and are listed for review. 95% intervals: bootstrap by clip / video.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/eval_system.py --config ml/configs/system_eval.yaml --run helmet_tune --fps 10 --tracking vehicles
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import random
import re
import sys
import zipfile
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in ("ml/scripts", "ml/evaluate", "edge"):
    sys.path.insert(0, str(REPO / p))

from common import fail, load_config, read_json, resolve  # noqa: E402

__version__ = "2.3.0"
LABEL_RE = re.compile(r"(D|P\d)(NoHelmet|Helmet)")


# ---------- pure helpers (unit tested) ----------

def parse_helmet_label(label: str) -> tuple[int, int]:
    """'DHelmetP1NoHelmet' -> (riders 2, without helmet 1)."""
    parts = LABEL_RE.findall(label)
    if not parts or "".join(a + b for a, b in parts) != label:
        raise ValueError(f"unexpected HELMET label {label!r}")
    return len(parts), sum(b == "NoHelmet" for _, b in parts)


def iou(a, b) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def union_box(boxes: list) -> tuple:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def box_at(track: dict, f: float, max_gap: int) -> tuple | None:
    """Labelled box at frame f: exact, or linear between two labelled frames at most max_gap apart."""
    fs, bs = track["frames"], track["boxes"]
    i = bisect_right(fs, f) - 1
    if i < 0:
        return None
    if fs[i] == f:
        return tuple(bs[i])
    if i + 1 >= len(fs) or fs[i + 1] - fs[i] > max_gap:
        return None
    a = (f - fs[i]) / (fs[i + 1] - fs[i])
    return tuple(p + a * (q - p) for p, q in zip(bs[i], bs[i + 1]))


def link(system_boxes: dict[int, tuple], units: list[dict], iou_min: float, max_gap: int) -> int | None:
    """Index of the unit overlapping the system track in most of the given frames (ties: higher IoU sum)."""
    votes: dict[int, list[float]] = defaultdict(list)
    for f, b in system_boxes.items():
        best, bi = iou_min, None
        for k, u in enumerate(units):
            g = box_at(u, f, max_gap)
            if g is not None and (v := iou(b, g)) >= best:
                best, bi = v, k
        if bi is not None:
            votes[bi].append(best)
    if not votes:
        return None
    k = max(votes, key=lambda i: (len(votes[i]), sum(votes[i])))
    return k if len(votes[k]) * 2 >= len(system_boxes) else None


def totals(rows: list[dict]) -> dict:
    return {k: sum(r[k] for r in rows) for k in rows[0]} if rows else {}


def rates(t: dict) -> dict:
    def q(a, b):
        return round(a / b, 4) if b else None
    false = t["fa_clean"] + t["fa_unlabelled"]
    return {"recall": q(t["tp"], t["positives"]), "false_alarm_rate": q(t["fa_clean"], t["negatives"]),
            "precision": q(t["tp"], t["tp"] + false),
            "rider_count_acc": q(t["riders_ok"], t["counted"]), "violator_count_acc": q(t["violators_ok"], t["counted"])}


def bootstrap(per_source: list[dict], n: int, seed: int) -> dict:
    """95% percentile intervals of the rates, resampling whole clips / videos."""
    rng, acc = random.Random(seed), defaultdict(list)
    for _ in range(n):
        for k, v in rates(totals([rng.choice(per_source) for _ in per_source])).items():
            if v is not None:
                acc[k].append(v)
    out = {}
    for k, v in acc.items():
        v.sort()
        out[k] = [round(v[int(0.025 * len(v))], 4), round(v[min(len(v) - 1, int(0.975 * len(v)))], 4)]
    return out


# ---------- labels ----------

def helmet_units(cfg: dict, clip: str) -> list[dict]:
    tr: dict[str, dict] = {}
    with zipfile.ZipFile(resolve(cfg["helmet"]["annotations"])) as z:
        rows = sorted(csv.DictReader(io.StringIO(z.read(f"annotation/{clip}.csv").decode())), key=lambda r: int(r["frame_id"]))
    for r in rows:
        u = tr.setdefault(r["track_id"], {"id": r["track_id"], "frames": [], "boxes": [], "label": r["label"]})
        x, y, w, h = (float(r[k]) for k in ("x", "y", "w", "h"))
        u["frames"].append(int(r["frame_id"]))
        u["boxes"].append((x, y, x + w, y + h))
    for u in tr.values():
        u["riders"], u["violators"] = parse_helmet_label(u["label"])
        u["gt"] = "positive" if u["violators"] else "negative"
        u["near"] = max(b[3] - b[1] for b in u["boxes"]) >= cfg["match"]["near_box_px"]
    return list(tr.values())


def ridesafe_units(cfg: dict, video: str) -> list[dict]:
    from eval_association import head_references
    from simulate_decision import gt_labels
    v = read_json(resolve(cfg["ridesafe"]["labels"]) / f"{video}.json")
    refs = head_references(v)[1]
    label = gt_labels(v, refs)
    heads: dict[str, float] = defaultdict(float)
    tr: dict[int, dict] = {}
    for f, objs in sorted(v["frames"].items(), key=lambda kv: int(kv[0])):
        for o in objs:
            if o["c"] == "motorcycle":
                u = tr.setdefault(o["t"], {"id": o["t"], "motor": o.get("a"), "frames": [], "boxes": []})
                u["frames"].append(int(f))
                u["boxes"].append(tuple(o["b"]))
            elif o["t"] in refs:
                heads[refs[o["t"]]] = max(heads[refs[o["t"]]], o["b"][3] - o["b"][1])
    for u in tr.values():
        u["gt"] = label.get(u["motor"], "unknown") if u["motor"] not in (None, "-1") else "unknown"
        u["near"] = heads.get(u["motor"], 0) >= cfg["match"]["near_head_px"]
        u["riders"] = u["violators"] = None
    return list(tr.values())


# ---------- edge chain ----------

def prepare(cache: dict, ecfg) -> dict:
    """Association of every frame (rule independent): the edge's groups, and per system track and frame the
    vehicle box, union box and heads."""
    from app.association import Detection, associate
    groups, tracks = [], defaultdict(dict)
    for fr in cache["frames"]:
        # plates are left out: they do not affect the decision and their crops would be cut from a blank frame
        g = associate([Detection(c, s, tuple(b), tid) for c, s, b, tid in fr["d"] if c != "plate"], ecfg.association)
        groups.append(g)
        for tid, v in g.items():
            tracks[tid][fr["f"]] = {
                "t": fr["t"], "cls": v.vehicle.cls, "box": v.vehicle.box,
                "union": union_box([v.vehicle.box] + [d.box for d in v.riders + v.heads]),
                "heads": [(h.cls, h.conf, h.box) for h in v.heads],
                "no": max((h.conf for h in v.heads if h.cls == "no_helmet"), default=0.0),
                "yes": max((h.conf for h in v.heads if h.cls == "helmet"), default=0.0)}
    return {"groups": groups, "tracks": tracks}


def decide(cache: dict, prep: dict, ecfg, repeats: bool = False) -> list[dict]:
    """Violations from the edge's CameraPipeline and HelmetRule; the prepared association replaces its own call.

    Since edge c662733 the pipeline drops repeats itself (decision 92). repeats=False switches that off, so the
    rule-only measurements of stops 1-3 stay reproducible; repeats=True is the live behaviour. Never combine
    repeats=True with drop_repeats: that would apply the rule twice."""
    import logging

    import app.pipeline as pl
    import numpy as np
    from app.capture import Frame
    from app.rules.helmet_rule import HelmetRule
    logging.getLogger("app").setLevel(logging.ERROR)
    blank = np.zeros((cache["size"][1], cache["size"][0], 3), np.uint8)
    pipe = pl.CameraPipeline(ecfg, [HelmetRule(ecfg.decision)])
    if not repeats:
        pipe.repeats.repeat_of = lambda state: None
    t0, jobs = datetime(2026, 1, 1, tzinfo=timezone.utc), []
    original, it = pl.associate, iter(prep["groups"])
    pl.associate = lambda dets, cfg: next(it)
    try:
        for k, fr in enumerate(cache["frames"]):
            jobs += pipe.process(Frame(k, fr["t"], t0 + timedelta(seconds=fr["t"]), blank), [])
    finally:
        pl.associate = original
    events = []
    for j in jobs + pipe.flush():
        r = j.event.result
        events.append({"track": r.track_id, "t": r.timestamp, "f": cache["frames"][r.frame_idx]["f"],
                       "riders": r.details["rider_count"], "violators": r.details["violator_count"],
                       "mean_conf": r.details["decision"]["mean_conf"]})
    return sorted(events, key=lambda e: e["t"])


def drop_repeats(events: list[dict], tracks: dict, gap_seconds: float, distance: float, size_ratio: float,
                 method: str = "apart") -> list[dict]:
    """One violation per motorcycle across track id changes (F9 measurement; the edge has its own copy since c662733).

    near    a violation is dropped when an earlier kept one belongs to a track that this track seems to continue
            (see continues)
    apart   near, and the two tracks must not be visible at the same time as two separate boxes
    chain   apart, but ids are followed through every track in between, also those without a violation
    """
    if method == "chain":
        root = chain_ids(tracks, gap_seconds, distance, size_ratio)
        kept, seen = [], set()
        for e in events:
            if root[e["track"]] not in seen:
                seen.add(root[e["track"]])
                kept.append(e)
        return kept
    kept = []
    for e in events:
        def seen(tid):  # only what the live system knows at the moment of the decision
            return {f: fr for f, fr in tracks[tid].items() if fr["t"] <= e["t"]}
        b = seen(e["track"])
        if not any(k["track"] == e["track"] or (continues(a := seen(k["track"]), b, gap_seconds, distance, size_ratio)
                                                and (method == "near" or not side_by_side(a, b))) for k in kept):
            kept.append(e)
    return kept


def side_by_side(a: dict, b: dict, same_iou: float = 0.5) -> bool:
    """True when both tracks have a box in the same frame and the boxes are different objects."""
    return any(iou(a[f]["box"], b[f]["box"]) < same_iou for f in a.keys() & b.keys())


def closeness(a: dict, b: dict) -> tuple[float, float, float]:
    """From the earlier track's last box before the later one starts, to the later one's first box:
    (seconds between, centre distance / mean box height, height ratio)."""
    if min(a) > min(b):
        a, b = b, a
    f0 = min(b)
    prev = a[max(f for f in a if f <= f0)]
    p, q = prev["box"], b[f0]["box"]
    hp, hq = p[3] - p[1], q[3] - q[1]
    d = (((p[0] + p[2] - q[0] - q[2]) / 2) ** 2 + ((p[1] + p[3] - q[1] - q[3]) / 2) ** 2) ** 0.5
    return b[f0]["t"] - prev["t"], d / ((hp + hq) / 2), min(hp, hq) / max(hp, hq)


def continues(a: dict, b: dict, gap_seconds: float, distance: float, size_ratio: float) -> bool:
    gap, d, r = closeness(a, b)
    return gap <= gap_seconds + 1e-9 and d <= distance and r >= size_ratio


def chain_ids(tracks: dict, gap_seconds: float, distance: float, size_ratio: float) -> dict[int, int]:
    """Track id -> id of the motorcycle's first track; each new track continues at most one ended track."""
    root, taken = {}, set()
    for tid in sorted(tracks, key=lambda t: min(tracks[t])):
        start = min(tracks[tid])
        ended = [(closeness(tracks[o], tracks[tid])[1], o) for o in root if o not in taken and max(tracks[o]) < start
                 and continues(tracks[o], tracks[tid], gap_seconds, distance, size_ratio)]
        if ended:
            o = min(ended)[1]
            taken.add(o)
            root[tid] = root[o]
        else:
            root[tid] = tid
    return root


def merge_heads(heads: list, same_iou: float) -> list:
    """Overlapping head boxes (cls, conf, box) are one head: the most confident box and its label stay."""
    out: list = []
    for h in sorted(heads, key=lambda h: -h[1]):
        if all(iou(h[2], k[2]) < same_iou for k in out):
            out.append(h)
    return out


def mode(v: list[int]) -> int:
    """Most frequent value, ties to the larger one."""
    c = Counter(v)
    return max(c, key=lambda k: (c[k], k))


def final_counts(track: dict, t: float, window_seconds: float, same_iou: float) -> tuple[int, int]:
    """(rider_count, violator_count) of a violation decided at t (decision 93): head boxes merged per frame, riders =
    mode over the window, violators = mode over the frames with a no_helmet box; the decision itself is unchanged."""
    win = [fr for fr in track.values() if 0 <= t - fr["t"] < window_seconds - 1e-9]
    merged = [merge_heads(fr["heads"], same_iou) for fr in win]
    violators = max(1, mode([sum(h[0] == "no_helmet" for h in m) for m, fr in zip(merged, win) if fr["no"] > 0]))
    return max(violators, mode([len(m) for m in merged])), violators


def miss_reason(u: dict, tracks: dict, key: str, mc: dict, max_gap: int) -> str:
    """Why a violating unit got no violation (first cause that applies)."""
    frames = [(fr, tid) for tid, fs in tracks.items() for f, fr in fs.items()
              if (g := box_at(u, f, max_gap)) is not None and iou(fr[key], g) >= mc["iou_min"]]
    if len(frames) < mc["min_visible_frames"]:
        return "vehicle tracked in too few frames"
    if len(frames) and sum(fr["cls"] == "motorcycle" for fr, _ in frames) * 2 < len(frames):
        return "classified as bicycle"
    no = sum(fr["no"] > 0 for fr, _ in frames)
    if no == 0:
        return "only helmet seen" if any(fr["yes"] > 0 for fr, _ in frames) else "no head linked"
    if len({tid for _, tid in frames}) > 1:
        return "no_helmet seen, rule not met, track id changed"
    return "no_helmet seen, rule not met"


def score_source(cache: dict, units: list[dict], ecfg, cfg: dict, prep: dict | None = None,
                 events: list[dict] | None = None, reasons_too: bool = True) -> tuple[dict, list[dict]]:
    mc = cfg["match"]
    helmet = cache["set"] == "helmet"
    key, gap = ("union", 3) if helmet else ("box", 10)
    prep = prep or prepare(cache, ecfg)
    tracks = prep["tracks"]
    if events is None:
        events = decide(cache, prep, ecfg)
    hit: dict[int, dict] = {}
    rows, dup, fa_unl, fa_unknown = [], 0, 0, 0
    for e in events:
        fs = {f: fr[key] for f, fr in tracks[e["track"]].items() if e["t"] - mc["lookback_seconds"] <= fr["t"] <= e["t"]}
        k = link(fs, units, mc["iou_min"], gap)
        gt = units[k]["gt"] if k is not None else "unlabelled"
        if k is None:
            fa_unl += 1
        elif k in hit:
            dup, gt = dup + 1, "duplicate"
        else:
            hit[k] = e
            fa_unknown += gt == "unknown"
        rows.append({"source": cache["source"], "kind": gt, **e, "unit": units[k]["id"] if k is not None else None,
                     "box": [round(v) for v in fs[max(fs)]]})
    out = {}
    played = [fr["f"] for fr in cache["frames"]]
    if "visible" not in prep:
        prep["visible"] = [sum(box_at(u, f, gap) is not None for f in played) >= mc["min_visible_frames"] for u in units]
    visible = prep["visible"]
    reasons = Counter()
    for k, u in enumerate(units if reasons_too else []):
        if u["gt"] == "positive" and visible[k] and k not in hit:
            reasons[miss_reason(u, tracks, key, mc, gap)] += 1
    for name, keep in (("all", [True] * len(units)), ("visible", visible), ("near", [v and u["near"] for v, u in zip(visible, units)])):
        pos = [k for k, u in enumerate(units) if keep[k] and u["gt"] == "positive"]
        neg = [k for k, u in enumerate(units) if keep[k] and u["gt"] == "negative"]
        tp = [k for k in pos if k in hit]
        c = [k for k in tp if units[k]["riders"] is not None]
        out[name] = {"positives": len(pos), "negatives": len(neg), "tp": len(tp), "fa_clean": sum(k in hit for k in neg),
                     "fa_unlabelled": fa_unl if name == "all" else 0, "on_unknown": fa_unknown if name == "all" else 0,
                     "duplicates": dup if name == "all" else 0, "counted": len(c),
                     "riders_ok": sum(hit[k]["riders"] == units[k]["riders"] for k in c),
                     "violators_ok": sum(hit[k]["violators"] == units[k]["violators"] for k in c)}
    return {"groups": out, "reasons": dict(reasons)}, rows


def edge_config(cfg: dict, fps: float, decision: dict | None = None, association: dict | None = None):
    from app.config import load_config as load_edge
    e = load_edge(resolve(cfg["edge_config"]), env={"CAM01_API_KEY": "offline"})
    return e.model_copy(update={
        "camera": e.camera.model_copy(update={"target_fps": fps}),
        "decision": e.decision.model_copy(update=decision or {}),
        "association": e.association.model_copy(update=association or {})})


def load_run(cfg: dict, run: str, fps: float, tracking: str = "vehicles", overrides: dict | None = None) -> list[tuple[dict, list[dict]]]:
    """Cached clips / videos of one split at a processing rate, tracked, with their labelled motorcycles."""
    from replay_edge import sample_frames
    from tracking import track_frames
    out = []
    for p in sorted((resolve(cfg["out"]) / "raw" / run).glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as g:
            c = json.load(g)
        c["frames"] = [c["frames"][i] for i in sample_frames(len(c["frames"]), c["fps"], fps)]
        c["frames"] = track_frames(c["frames"], c["size"], c["names"], tracking, overrides=overrides)
        c["fps"] = min(fps, c["fps"])
        out.append((c, helmet_units(cfg, c["source"]) if c["set"] == "helmet" else ridesafe_units(cfg, c["source"])))
    return out


def evaluate(data: list, ecfg, cfg: dict, ci: bool = True) -> tuple[dict, list[dict]]:
    per, rows, reasons = [], [], Counter()
    for cache, units in data:
        s, r = score_source(cache, units, ecfg, cfg)
        per.append(s["groups"])
        reasons.update(s["reasons"])
        rows += r
    res = {"sources": len(per), "missed_reasons_visible": dict(reasons.most_common())}
    for g in ("all", "visible", "near"):
        src = [p[g] for p in per]
        t = totals(src)
        res[g] = {**t, **rates(t)}
        if ci:
            res[g]["ci95"] = bootstrap(src, int(cfg["bootstrap"]["n"]), int(cfg["bootstrap"]["seed"]))
    return res, rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--run", required=True, nargs="+", help="folder(s) written by replay_edge.py, under `out`")
    ap.add_argument("--fps", type=float, required=True, nargs="+")
    ap.add_argument("--tracking", default=["vehicles"], nargs="+", choices=["edge", "keep_all", "vehicles"])
    args = ap.parse_args()
    cfg = load_config(args.config)
    for run, fps, mode in product(args.run, args.fps, args.tracking):
        data = load_run(cfg, run, fps, mode)
        if not data:
            fail(f"no cached detections for {run}")
        ecfg = edge_config(cfg, data[0][0]["fps"])
        res, rows = evaluate(data, ecfg, cfg)
        name = f"{run}_{fps:g}fps_{mode}"
        (resolve(cfg["out"]) / f"result_{name}.json").write_text(json.dumps(
            {"script_version": __version__, "run": run, "fps": fps, "tracking": mode, "decision": ecfg.decision.model_dump(),
             "association": ecfg.association.model_dump(), "result": res, "events": rows}, indent=1), encoding="utf-8")
        print(f"== {name} ({res['sources']} sources)")
        for g in ("all", "visible", "near"):
            print(f"  {g}: " + json.dumps(res[g]))
        print("  missed (visible):", res["missed_reasons_visible"])


if __name__ == "__main__":
    main()
