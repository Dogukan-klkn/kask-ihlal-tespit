"""RideSafe-400 CVAT-for-video XML -> per-video intermediate JSON + associations.json.

- Boxes with outside="1" are skipped; polylines/polygons are ignored.
- Labels are mapped with `ridesafe.label_map`; unknown labels are counted and reported.
- Rider-motor links (rider.association_id == motorcycle.motor_track_id) go to associations.json
  and are used as ground truth for rider counts in system-level evaluation (PROJE.md 13.2a, 15.2).

Output (under <out_root>/interim/ridesafe/):
  videos/<video>.json   {"width","height","step","frames": {frame: [{"c","t","b",["a"],["lp"]}]}}
  associations.json     {video: {motor_id: {"motor_tracks": [...], "rider_tracks": [...]}}}
  convert_summary.json  box counts per class, riders-per-motor histogram, unknown labels

Usage: python ml/scripts/convert_ridesafe.py [--config ...] [--videosets videoset1 ...]
"""
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from common import fail, load_config, require_dir, require_file, resolve, run_main, write_json

__version__ = "1.0.0"

ASSOC_ATTR = {"rider": "association_id", "motorcycle": "motor_track_id"}


def _attr(el: ET.Element, name: str) -> str | None:
    for a in el.findall("attribute"):
        if a.get("name") == name:
            return (a.text or "").strip()
    return None


def parse_cvat_video_xml(xml_bytes: bytes, label_map: dict[str, str], min_box_px: float) -> dict:
    root = ET.fromstring(xml_bytes)
    meta = root.find("meta")
    job = meta.find("job") if meta.find("job") is not None else meta.find("task")
    # Job exports keep original_size under meta/, task exports under meta/task/ (videoset2-4).
    size = meta.find("original_size")
    if size is None and job is not None:
        size = job.find("original_size")
    if job is None or size is None:
        fail("Unexpected CVAT XML: missing meta/job|task or original_size")
    width = int(size.findtext("width"))
    height = int(size.findtext("height"))
    ff = job.findtext("frame_filter") or ""
    m = re.search(r"step\s*=\s*(\d+)", ff)
    step = int(m.group(1)) if m else 1

    frames: dict[int, list[dict]] = defaultdict(list)
    counts: Counter = Counter()
    unknown: Counter = Counter()
    dropped_small = 0
    # source label -> {association value -> set(track ids)}
    links: dict[str, dict[str, set[int]]] = {"rider": defaultdict(set), "motorcycle": defaultdict(set)}

    for track in root.iter("track"):
        src = track.get("label")
        tid = int(track.get("id"))
        target = label_map.get(src)
        boxes = track.findall("box")
        if target is None:
            if boxes:
                unknown[src] += len(boxes)
            continue
        assoc_name = ASSOC_ATTR.get(src)
        for b in boxes:
            if b.get("outside") == "1":
                continue
            x1, y1, x2, y2 = (float(b.get(k)) for k in ("xtl", "ytl", "xbr", "ybr"))
            x1, x2 = max(0.0, min(x1, x2)), min(float(width), max(x1, x2))
            y1, y2 = max(0.0, min(y1, y2)), min(float(height), max(y1, y2))
            if (x2 - x1) < min_box_px or (y2 - y1) < min_box_px:
                dropped_small += 1
                continue
            rec = {"c": target, "t": tid, "b": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)]}
            if assoc_name:
                val = _attr(b, assoc_name)
                if val not in (None, "", "-1"):
                    rec["a"] = val
                    links[src][val].add(tid)
            if target == "plate":
                lp = _attr(b, "lp_number")
                if lp and lp != "#":
                    rec["lp"] = lp
            frames[int(b.get("frame"))].append(rec)
            counts[target] += 1

    assoc = {}
    for motor_id, mtracks in links["motorcycle"].items():
        assoc[motor_id] = {"motor_tracks": sorted(mtracks),
                           "rider_tracks": sorted(links["rider"].get(motor_id, set()))}
    orphan_riders = sorted(t for k, ts in links["rider"].items() if k not in links["motorcycle"] for t in ts)

    return {
        "width": width, "height": height, "step": step,
        "start_frame": int(job.findtext("start_frame") or 0),
        "stop_frame": int(job.findtext("stop_frame") or 0),
        "frames": {str(f): frames[f] for f in sorted(frames)},
        "counts": dict(counts), "unknown_labels": dict(unknown), "dropped_small": dropped_small,
        "associations": assoc, "orphan_rider_tracks": orphan_riders,
    }


def riders_per_motor(assoc: dict) -> Counter:
    hist: Counter = Counter()
    for m in assoc.values():
        n = len(m["rider_tracks"])
        hist["3+" if n >= 3 else str(n)] += 1
    return hist


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--videosets", nargs="*", help="override ridesafe.videosets")
    args = ap.parse_args()
    cfg = load_config(args.config)
    rs = cfg["ridesafe"]
    rs_dir = require_dir(resolve(cfg["raw_root"]) / rs["dir"], "RideSafe-400 folder")
    out = resolve(cfg["out_root"]) / "interim" / "ridesafe"
    label_map = rs["label_map"]
    min_px = float(cfg["frame_sampling"]["min_box_px"])

    all_assoc: dict = {}
    total = Counter()
    unknown = Counter()
    hist = Counter()
    per_videoset = {}
    step_mismatch = []
    for vs in args.videosets or rs["videosets"]:
        zp = require_file(rs_dir / rs["xml_zip"].format(videoset=vs), f"XML zip of {vs}")
        n = 0
        with zipfile.ZipFile(zp) as z:
            for name in sorted(x for x in z.namelist() if x.lower().endswith(".xml")):
                video = Path(name).stem
                d = parse_cvat_video_xml(z.read(name), label_map, min_px)
                if d["step"] != rs["annotation_step"]:
                    step_mismatch.append((video, d["step"]))
                assoc = d.pop("associations")
                d.pop("orphan_rider_tracks")
                d.update(video=video, videoset=vs)
                write_json(out / "videos" / f"{video}.json", d)
                all_assoc[video] = assoc
                total.update(d["counts"])
                unknown.update(d["unknown_labels"])
                hist.update(riders_per_motor(assoc))
                n += 1
        per_videoset[vs] = n
        print(f"{vs}: {n} videos converted")

    write_json(out / "associations.json", all_assoc)
    summary = {
        "script_version": __version__, "videosets": per_videoset,
        "box_counts_all_annotated_frames": dict(total), "unknown_labels": dict(unknown),
        "riders_per_motor": dict(sorted(hist.items())), "step_mismatch": step_mismatch,
    }
    write_json(out / "convert_summary.json", summary)
    print("Box counts:", dict(total))
    print("Riders per motor:", dict(sorted(hist.items())))
    if unknown:
        print("WARNING unknown labels:", dict(unknown))
    if step_mismatch:
        print("WARNING annotation step differs from config for:", step_mismatch[:5])


if __name__ == "__main__":
    run_main(main)
