"""Video-level train/val/test split for RideSafe-400 (PROJE.md 13.2a, 13.4).

Each videoset is split independently (sorted names, RNG seeded with seed + videoset name),
so adding a new videoset later never changes the assignments of existing videos.
Only videosets whose videos are present are split.

Usage: python ml/scripts/make_split.py [--config ml/configs/prep.yaml]
"""
from __future__ import annotations

import argparse
import csv
import random
import zipfile
from pathlib import Path

from common import (SPLITS, fail, load_config, read_json, require_dir, resolve,
                    run_main, write_json)

__version__ = "1.0.0"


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
    existing = read_json(split_path) if split_path.is_file() else None
    data = update_split(existing, available, ratios, seed)
    data["script_version"] = __version__
    write_json(split_path, data)
    added = write_angles_template(resolve(rs["angles_file"]), data)
    print(f"Split written to {split_path}: {data['summary']}")
    print(f"Angle template: {added} test videos added to {rs['angles_file']}")


if __name__ == "__main__":
    run_main(main)
