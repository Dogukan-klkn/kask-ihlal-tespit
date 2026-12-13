"""Video-level train/val/test split for RideSafe-400 (PROJE.md 13.2a, 13.4).

Each videoset is split independently (sorted names, RNG seeded with seed + videoset name),
so adding a new videoset later never changes the assignments of existing videos.
Only videosets whose videos are present are split.

split.by = session_guard (v2, PROJE.md 13.4): the clips are consecutive one-minute parts of the same
drives, so a random video split puts neighbours into train and test. Here val/test only hold clips
that were never trained on (see split.base_split_file) and are more than `guard_minutes` away from
every base train clip; new clips too close to a held-out clip are left unused.

Usage: python ml/scripts/make_split.py [--config ml/configs/prep.yaml]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import random
import zipfile
from collections import Counter
from pathlib import Path

from common import (SPLITS, fail, load_config, read_json, require_dir, resolve,
                    run_main, write_json)

__version__ = "1.1.0"


def split_counts(n: int, ratios: dict[str, float]) -> dict[str, int]:
    """Largest-remainder rounding so the counts always sum to n."""
    total = sum(ratios[s] for s in SPLITS)
    if total <= 0:
        fail("Split ratios must be positive")
    raw = {s: n * ratios[s] / total for s in SPLITS}
    counts = {s: int(raw[s]) for s in SPLITS}
    rest = n - sum(counts.values())
    for s in sorted(SPLITS, key=lambda s: (-(raw[s] - counts[s]), SPLITS.index(s)))[:rest]:
        counts[s] += 1
    return counts


def split_videoset(names: list[str], videoset: str, ratios: dict[str, float], seed: int) -> dict[str, str]:
    names = sorted(names)
    rng = random.Random(f"{seed}:{videoset}")
    rng.shuffle(names)
    counts = split_counts(len(names), ratios)
    out: dict[str, str] = {}
    i = 0
    for s in SPLITS:
        for name in names[i:i + counts[s]]:
            out[name] = s
        i += counts[s]
    return out


def list_videos(rs_dir: Path, videoset: str, zip_patterns: list[str]) -> list[str]:
    names: list[str] = []
    for pat in zip_patterns:
        zp = rs_dir / pat.format(videoset=videoset)
        if not zp.is_file():
            return []  # videos of this videoset are not downloaded
        with zipfile.ZipFile(zp) as z:
            names += [Path(n).stem for n in z.namelist() if n.lower().endswith(".mp4")]
    return names


def update_split(existing: dict | None, available: dict[str, list[str]], ratios: dict, seed: int) -> dict:
    data = existing or {"by": "video", "seed": seed, "ratios": ratios, "videosets": {}, "videos": {}}
    if existing and (existing.get("seed") != seed or existing.get("ratios") != ratios):
        fail("Existing split file was made with a different seed/ratios; refusing to mix. "
             "Delete it explicitly if a full re-split is intended.")
    for vs, names in available.items():
        if vs in data["videosets"]:
            known = {v for v, m in data["videos"].items() if m["videoset"] == vs}
            if known != set(names):
                fail(f"Video list of {vs} changed since the split was made; refusing to re-split silently.")
            continue
        for name, s in split_videoset(names, vs, ratios, seed).items():
            if name in data["videos"]:
                fail(f"Video {name} appears in more than one videoset")
            data["videos"][name] = {"videoset": vs, "split": s}
        data["videosets"][vs] = {"n_videos": len(names)}
    data["videos"] = dict(sorted(data["videos"].items()))
    data["summary"] = {s: sum(1 for m in data["videos"].values() if m["split"] == s) for s in SPLITS}
    return data


def clip_minutes(video: str) -> float:
    """Start time of a RideSafe clip (YYYYMMDDhhmmss_0060) in minutes."""
    return (dt.datetime.strptime(video[:14], "%Y%m%d%H%M%S") - dt.datetime(2000, 1, 1)).total_seconds() / 60


def nearest_minutes(video: str, others) -> float:
    return min((abs(clip_minutes(video) - clip_minutes(o)) for o in others), default=float("inf"))


def drive_chains(videos: list[str], guard: float) -> list[list[str]]:
    """Group clips so that clips of different groups are more than `guard` minutes apart."""
    chains: list[list[str]] = []
    for v in sorted(videos, key=clip_minutes):
        if chains and clip_minutes(v) - clip_minutes(chains[-1][-1]) <= guard:
            chains[-1].append(v)
        else:
            chains.append([v])
    return chains


def guarded_split(base: dict[str, str], new: list[str], guard: float,
                  weight: dict[str, int]) -> dict[str, str]:
    """video -> train | val | test | unused_base | unused_new.

    Base train clips stay in train. Base val/test clips keep their split if they are clean, otherwise
    they are unused. Clean new clips are assigned to val/test as whole drive chains, balancing the
    number of clips first and `weight` (no_helmet boxes) second; the result is deterministic."""
    train = [v for v, s in base.items() if s == "train"]
    held = {v: s for v, s in base.items() if s != "train" and nearest_minutes(v, train) > guard}
    out = {v: ("train" if s == "train" else held.get(v, "unused_base")) for v, s in base.items()}
    clean_new = [v for v in new if nearest_minutes(v, train) > guard]
    fixed, free = [], []
    for chain in drive_chains([*held, *clean_new], guard):
        kinds = {held[v] for v in chain if v in held}
        if len(kinds) > 1:
            fail(f"Drive chain {chain[0]}..{chain[-1]} holds both base val and base test clips")
        (fixed.append((chain, kinds.pop())) if kinds else free.append(chain))
    best = None
    for combo in itertools.product(("val", "test"), repeat=len(free)):
        groups = fixed + list(zip(free, combo))
        n, w = Counter(), Counter()
        for chain, s in groups:
            n[s] += len(chain)
            w[s] += sum(weight.get(v, 0) for v in chain)
        key = (abs(n["val"] - n["test"]) > 1, abs(w["val"] - w["test"]), abs(n["val"] - n["test"]), combo)
        if best is None or key < best[0]:
            best = (key, groups)
    for chain, s in best[1]:
        out.update({v: s for v in chain})
    hold = [v for v, s in out.items() if s in ("val", "test")]
    for v in new:
        if v not in out:
            out[v] = "train" if nearest_minutes(v, hold) > guard else "unused_new"
    return out


def check_guard(split: dict[str, str], base: dict[str, str], guard: float) -> None:
    parts = {s: [v for v, x in split.items() if x == s] for s in SPLITS}
    base_train = [v for v, s in base.items() if s == "train"]
    for a, b in (("val", "train"), ("test", "train"), ("val", "test")):
        for v in parts[a]:
            if nearest_minutes(v, parts[b]) <= guard:
                fail(f"{v} ({a}) is within {guard} min of a {b} clip")
    for v in parts["val"] + parts["test"]:
        if nearest_minutes(v, base_train) <= guard:
            fail(f"{v} is within {guard} min of a base train clip")


def write_angles_template(path: Path, split: dict) -> int:
    """Add test videos missing from the angle file (rear/front/mixed is filled in by hand)."""
    rows: list[dict] = []
    if path.is_file():
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    have = {r["video"] for r in rows}
    added = 0
    for v, m in split["videos"].items():
        if m["split"] == "test" and v not in have:
            rows.append({"video": v, "videoset": m["videoset"], "angle": ""})
            added += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["video", "videoset", "angle"])
        w.writeheader()
        w.writerows(rows)
    return added


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    args = ap.parse_args()
    cfg = load_config(args.config)
    rs = cfg["ridesafe"]
    rs_dir = require_dir(resolve(cfg["raw_root"]) / rs["dir"], "RideSafe-400 folder")
    ratios = {s: float(cfg["split"][s]) for s in SPLITS}
    seed = int(cfg["split"]["seed"])

    available = {}
    for vs in rs["videosets"]:
        names = list_videos(rs_dir, vs, rs["video_zips"])
        if not names:
            print(f"WARNING: no videos found for {vs}; skipped")
            continue
        available[vs] = names
    if not available:
        fail("No RideSafe videos found for the configured videosets")

    split_path = resolve(rs["split_file"])
    if cfg["split"]["by"] == "session_guard":
        guard = float(cfg["split"]["guard_minutes"])
        base_data = read_json(resolve(cfg["split"]["base_split_file"]))["videos"]
        base = {v: m["split"] for v, m in base_data.items()}
        vs_of = {v: vs for vs, names in available.items() for v in names}
        if not set(base) <= set(vs_of):
            fail("Base split lists videos that are not available")
        ann = resolve(cfg["out_root"]) / "interim" / "ridesafe" / "videos"
        weight = {v: sum(r["c"] == "no_helmet" for recs in read_json(ann / f"{v}.json")["frames"].values()
                         for r in recs) for v in vs_of}
        assigned = guarded_split(base, sorted(v for v in vs_of if v not in base), guard, weight)
        check_guard(assigned, base, guard)
        if split_path.is_file() and {v: m["split"] for v, m in read_json(split_path)["videos"].items()} != \
                {v: s for v, s in assigned.items() if s in SPLITS}:
            fail(f"{split_path.name} exists with different assignments; refusing to overwrite")
        data = {"by": "session_guard", "seed": seed, "ratios": None, "guard_minutes": guard,
                "base_split_file": cfg["split"]["base_split_file"],
                "videosets": {vs: {"n_videos": len(n)} for vs, n in available.items()},
                "videos": {v: {"videoset": vs_of[v], "split": s} for v, s in sorted(assigned.items())
                           if s in SPLITS},
                "unused": {v: s for v, s in sorted(assigned.items()) if s not in SPLITS},
                "summary": dict(Counter(assigned.values())), "script_version": __version__}
        write_json(split_path, data)
        added = write_angles_template(resolve(rs["angles_file"]), data)
        print(f"Split written to {split_path}: {data['summary']}; {added} videos need an angle")
        return
    existing = read_json(split_path) if split_path.is_file() else None
    data = update_split(existing, available, ratios, seed)
    data["script_version"] = __version__
    write_json(split_path, data)
    added = write_angles_template(resolve(rs["angles_file"]), data)
    print(f"Split written to {split_path}: {data['summary']}")
    print(f"Angle template: {added} test videos added to {rs['angles_file']}")


if __name__ == "__main__":
    run_main(main)
