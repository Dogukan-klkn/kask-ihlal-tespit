"""Error analyses on the tune splits: repeated violations, rider count, parked motorcycles, head links (PLAN F9 stop 2).

  repeats   violations of the same motorcycle after a track id change: size of the problem and drop_repeats settings
  counts    why rider_count is too high: same head twice, a neighbour's head, or the maximum over the window
  riders    the same on RideSafe, where the camera often looks from behind
  options   candidate rules with intervals, with and without the repeat rule
  parked    vehicle tracks that do not move: how many give a violation
  links     head -> motorcycle accuracy on RideSafe with detected boxes, per rider_motor_overlap_min
Every part is also available with merged head boxes (one label per head) where it matters.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/analyze_events.py --config ml/configs/system_eval.yaml --what repeats counts parked links
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from collections import Counter
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_system import (bootstrap, box_at, decide, drop_repeats, edge_config, iou, load_config, load_run, prepare,  # noqa: E402
                         rates, read_json, resolve, score_source, totals)

__version__ = "1.0.0"
HEADS = ("helmet", "no_helmet")
RULES = {  # settings compared in the report
    "interim": {},
    "0.45/0.5/3/0.60": {"window_seconds": 0.45, "min_positive_ratio": 0.5, "min_frames": 3, "no_helmet_mean_conf_min": 0.60},
    "0.45/0.5/3/0.70": {"window_seconds": 0.45, "min_positive_ratio": 0.5, "min_frames": 3, "no_helmet_mean_conf_min": 0.70},
    "1.0/0.7/3/0.60": {"window_seconds": 1.0, "min_positive_ratio": 0.7, "min_frames": 3, "no_helmet_mean_conf_min": 0.60},
    "1.0/0.7/3/0.70": {"window_seconds": 1.0, "min_positive_ratio": 0.7, "min_frames": 3, "no_helmet_mean_conf_min": 0.70},
}


def merge_heads(heads: list, same_iou: float, conf=lambda h: h[1], box=lambda h: h[2]) -> list:
    """Overlapping head boxes are one head: the most confident box (and its label) stays."""
    out: list = []
    for h in sorted(heads, key=lambda h: -conf(h)):
        if all(iou(box(h), box(k)) < same_iou for k in out):
            out.append(h)
    return out


def with_merged_heads(cache: dict, same_iou: float) -> dict:
    frames = [{**fr, "d": [d for d in fr["d"] if d[0] not in HEADS] + merge_heads([d for d in fr["d"] if d[0] in HEADS], same_iou)}
              for fr in cache["frames"]]
    return {**cache, "frames": frames}


def mode(v: list[int]) -> int:
    """Most frequent value, ties to the larger one (as the edge does for violator_count)."""
    c = Counter(v)
    return max(c, key=lambda k: (c[k], k))


def where_is(head: tuple, unit: dict, others: list[dict], f: int) -> str:
    """Position of a head centre relative to the labelled motorcycle + riders boxes."""
    x, y = (head[0] + head[2]) / 2, (head[1] + head[3]) / 2

    def inside(u):
        b = box_at(u, f, 3)
        return b is not None and b[0] <= x <= b[2] and b[1] <= y <= b[3]
    own, other = inside(unit), any(inside(u) for u in others)
    return {(True, False): "own box only", (False, True): "neighbour", (True, True): "own and neighbour box overlap",
            (False, False): "outside every labelled box"}[own, other]


def surplus_causes(heads: list, riders: int, unit: dict, others: list[dict], f: int, same_iou: float) -> Counter:
    """Attribute the heads above the labelled rider count: double boxes first, then by position."""
    merged = merge_heads(heads, same_iou)
    left, out = len(heads) - riders, Counter()
    out["same head twice"] = min(left, len(heads) - len(merged))
    left -= out["same head twice"]
    places = Counter(where_is(h[2], unit, others, f) for h in merged)
    for p in ("neighbour", "outside every labelled box", "own and neighbour box overlap", "own box only"):
        out[p] = min(left, places[p])
        left -= out[p]
    return out


def summary(groups: list[dict]) -> dict:
    t = totals(groups)
    return {k: t[k] for k in ("tp", "positives", "fa_clean", "negatives", "fa_unlabelled", "on_unknown", "duplicates")} | rates(t)


def repeats(cfg: dict) -> dict:
    rc, out = cfg["repeats"], {}
    grid = [None, *product(rc["gap_seconds"], rc["distance"], rc["size_ratio"], ("near", "apart", "chain"))]
    for run, fps in (("ridesafe_tune", 15), ("ridesafe_tune", 10), ("ridesafe_tune", 8.3), ("helmet_tune", 10)):
        data = load_run(cfg, run, fps)
        preps = [prepare(c, edge_config(cfg, fps)) for c, _ in data]
        for name, dec in RULES.items():
            ecfg = edge_config(cfg, fps, dec)
            evs = [decide(c, p, ecfg) for (c, _), p in zip(data, preps)]
            for g in grid:
                rows = [score_source(c, u, ecfg, cfg, p, e if g is None else drop_repeats(e, p["tracks"], *g), False)[0]["groups"]["all"]
                        for (c, u), p, e in zip(data, preps, evs)]
                out[f"{run} {fps:g} | {name} | {'off' if g is None else '/'.join(map(str, g))}"] = summary(rows)
    return out


def counts(cfg: dict) -> dict:
    out, same = {}, float(cfg["head_same_iou"])
    data = load_run(cfg, "helmet_tune", 10)
    preps = [prepare(c, edge_config(cfg, 10)) for c, _ in data]
    for name, dec in RULES.items():
        ecfg = edge_config(cfg, 10, dec)
        n, err, causes, events_with, ok = 0, Counter(), Counter(), Counter(), Counter()
        for (c, units), p in zip(data, preps):
            by_id = {u["id"]: u for u in units}
            for r in score_source(c, units, ecfg, cfg, p, None, False)[1]:
                if r["kind"] != "positive":
                    continue
                u = by_id[r["unit"]]
                others = [v for v in units if v is not u]
                win = {f: fr for f, fr in p["tracks"][r["track"]].items() if 0 <= r["t"] - fr["t"] < ecfg.decision.window_seconds - 1e-9}
                raw = [len(fr["heads"]) for fr in win.values()]
                one = [len(merge_heads(fr["heads"], same)) for fr in win.values()]
                pos = [f for f, fr in win.items() if fr["no"] > 0]
                n += 1
                err[r["riders"] - u["riders"]] += 1
                for k, v in (("maximum (edge)", max(raw)), ("mode", mode(raw)), ("maximum, merged heads", max(one)),
                             ("mode, merged heads", mode(one))):
                    ok["riders: " + k] += v == u["riders"]
                for k, v in (("edge", r["violators"]), ("merged heads", mode([sum(h[0] == "no_helmet" for h in merge_heads(win[f]["heads"], same)) for f in pos]))):
                    ok["violators: " + k] += v == u["violators"]
                if r["riders"] > u["riders"]:
                    f = max(win, key=lambda f: len(win[f]["heads"]))
                    s = surplus_causes(win[f]["heads"], u["riders"], u, others, f, same)
                    causes.update(s)
                    events_with.update(k for k, v in s.items() if v)
                    ok["too high, but mode is right"] += mode(raw) == u["riders"]
        out[name] = {"violations": n, "error": dict(sorted(err.items())), "surplus_heads": dict(causes),
                     "violations_with_cause": dict(events_with), "correct": dict(ok)}
    for run, fps in (("ridesafe_tune", 15), ("ridesafe_tune", 10), ("ridesafe_tune", 8.3), ("helmet_tune", 10)):
        data = load_run(cfg, run, fps)
        for label, d in (("as detected", data), ("merged heads", [(with_merged_heads(c, same), u) for c, u in data])):
            preps = [prepare(c, edge_config(cfg, fps)) for c, _ in d]
            for name, dec in RULES.items():
                ecfg = edge_config(cfg, fps, dec)
                out[f"{run} {fps:g} | {name} | {label}"] = summary(
                    [score_source(c, u, ecfg, cfg, p, None, False)[0]["groups"]["all"] for (c, u), p in zip(d, preps)])
    return out


def riders(cfg: dict) -> dict:
    """rider_count on RideSafe: labelled riders of the motorcycle (association_id) against ways of counting heads."""
    out, same = {}, float(cfg["head_same_iou"])
    for fps in (15, 10):
        data = load_run(cfg, "ridesafe_tune", fps)
        preps = [prepare(c, edge_config(cfg, fps)) for c, _ in data]
        for name, dec in RULES.items():
            ecfg, n, ok, over, under = edge_config(cfg, fps, dec), 0, Counter(), Counter(), Counter()
            for (c, units), p in zip(data, preps):
                v = read_json(resolve(cfg["ridesafe"]["labels"]) / f"{c['source']}.json")
                people: dict = {}
                for objs in v["frames"].values():
                    for o in objs:
                        if o["c"] == "rider":
                            people.setdefault(o.get("a"), set()).add(o["t"])
                motor = {u["id"]: u["motor"] for u in units}
                for r in score_source(c, units, ecfg, cfg, p, None, False)[1]:
                    if r["kind"] != "positive" or motor[r["unit"]] not in people:
                        continue
                    gt = len(people[motor[r["unit"]]])
                    win = [fr["heads"] for fr in p["tracks"][r["track"]].values() if 0 <= r["t"] - fr["t"] < ecfg.decision.window_seconds - 1e-9]
                    raw, one = [len(h) for h in win], [len(merge_heads(h, same)) for h in win]
                    n += 1
                    for k, g in (("maximum (edge)", max(raw)), ("mode", mode(raw)), ("maximum, merged heads", max(one)), ("mode, merged heads", mode(one))):
                        ok[k] += g == gt
                        over[k] += g > gt
                        under[k] += g < gt
            out[f"{fps} | {name}"] = {"violations": n, "correct": dict(ok), "too_high": dict(over), "too_low": dict(under)}
    return out


def options(cfg: dict) -> dict:
    """Candidate rules with intervals, with and without the repeat rule (gap 1 s, distance 1.0, size 0.7, apart)."""
    out = {}
    for run, fps in (("ridesafe_tune", 15), ("ridesafe_tune", 10), ("ridesafe_tune", 8.3), ("helmet_tune", 10)):
        data = load_run(cfg, run, fps)
        preps = [prepare(c, edge_config(cfg, fps)) for c, _ in data]
        for name, dec in {**RULES, "1.4/0.7/5/0.70": {"window_seconds": 1.4, "min_positive_ratio": 0.7, "min_frames": 5, "no_helmet_mean_conf_min": 0.70},
                          "single frame 0.70": {"window_seconds": 0.001, "min_positive_ratio": 0.5, "min_frames": 1, "no_helmet_mean_conf_min": 0.70}}.items():
            ecfg = edge_config(cfg, fps, dec)
            evs = [decide(c, p, ecfg) for (c, _), p in zip(data, preps)]
            for label, e2 in (("", evs), (" + repeat rule", [drop_repeats(e, p["tracks"], 1.0, 1.0, 0.7) for e, p in zip(evs, preps)])):
                g = [score_source(c, u, ecfg, cfg, p, e, False)[0]["groups"] for (c, u), p, e in zip(data, preps, e2)]
                a = [x["all"] for x in g]
                out[f"{run} {fps:g} | {name}{label}"] = summary(a) | {"ci95": bootstrap(a, int(cfg["bootstrap"]["n"]), 0),
                                                                     "near_recall": rates(totals([x["near"] for x in g]))["recall"]}
    return out


def movement(fs: dict) -> tuple[float, float]:
    """(duration in seconds, range of the box centre / median box height) of a system track."""
    b = [fr["box"] for fr in fs.values()]
    x, y = [(v[0] + v[2]) / 2 for v in b], [(v[1] + v[3]) / 2 for v in b]
    h = sorted(v[3] - v[1] for v in b)[len(b) // 2]
    t = [fr["t"] for fr in fs.values()]
    return max(t) - min(t), math.hypot(max(x) - min(x), max(y) - min(y)) / h


def parked(cfg: dict) -> dict:
    pc, out = cfg["parked"], {}
    data = load_run(cfg, "helmet_tune", 10)
    preps = [prepare(c, edge_config(cfg, 10)) for c, _ in data]
    for name, dec in RULES.items():
        ecfg, n, heads, rows = edge_config(cfg, 10, dec), 0, 0, []
        for (c, units), p in zip(data, preps):
            still = {t for t, fs in p["tracks"].items() if (m := movement(fs))[0] >= pc["min_seconds"] and m[1] <= pc["max_move"]}
            n += len(still)
            heads += sum(any(fr["no"] or fr["yes"] for fr in p["tracks"][t].values()) for t in still)
            rows += [r for r in score_source(c, units, ecfg, cfg, p, None, False)[1] if r["track"] in still]
        out[name] = {"still_tracks": n, "with_a_linked_head": heads, "violations": dict(Counter(r["kind"] for r in rows)), "rows": rows}
    return out


def links(cfg: dict) -> dict:
    from app.association import Detection, associate
    from eval_association import head_references
    res = {o: Counter() for o in cfg["overlap"]}
    acfg = {o: edge_config(cfg, 15, None, {"rider_motor_overlap_min": o}).association for o in cfg["overlap"]}
    for p in sorted((resolve(cfg["out"]) / "raw" / "ridesafe_tune").glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as g:
            raw = {fr["f"]: fr["d"] for fr in json.load(g)["frames"]}
        v = read_json(resolve(cfg["ridesafe"]["labels"]) / f"{p.name[:-8]}.json")
        refs = head_references(v)[1]
        for f, objs in v["frames"].items():
            dets = [Detection(c, s, tuple(b), i if c in ("motorcycle", "bicycle") else None)
                    for i, (c, s, b) in enumerate(raw.get(int(f), [])) if c != "plate"]
            motors = {o.get("a"): o["b"] for o in objs if o["c"] == "motorcycle"}

            def best(box, classes):
                c = max((d for d in dets if d.cls in classes), key=lambda d: iou(d.box, box), default=None)
                return c if c is not None and iou(c.box, box) >= 0.5 else None
            pairs = []
            for o in objs:
                if o["c"] in HEADS and o["t"] in refs and refs[o["t"]] in motors:
                    h, m = best(o["b"], HEADS), best(motors[refs[o["t"]]], ("motorcycle", "bicycle"))
                    if h and m:
                        pairs.append((h, m.track_id))
            for o, a in acfg.items():
                owner = {id(h): t for t, g in associate(dets, a).items() for h in g.heads}
                for h, m in pairs:
                    res[o]["right" if owner.get(id(h)) == m else "none" if id(h) not in owner else "other motorcycle"] += 1
    return {str(o): {**c, "accuracy": round(c["right"] / sum(c.values()), 4)} for o, c in res.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--what", nargs="+", required=True, choices=["repeats", "counts", "riders", "options", "parked", "links"])
    args = ap.parse_args()
    cfg = load_config(args.config)
    for what in args.what:
        res = {"repeats": repeats, "counts": counts, "riders": riders, "options": options, "parked": parked, "links": links}[what](cfg)
        (resolve(cfg["out"]) / f"analysis_{what}.json").write_text(json.dumps({"script_version": __version__, "result": res}, indent=1), encoding="utf-8")
        print(f"== {what}")
        for k, v in res.items():
            print(" ", k, json.dumps({a: b for a, b in v.items() if a != "rows"}))


if __name__ == "__main__":
    main()
