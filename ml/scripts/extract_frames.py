"""Sample annotated RideSafe frames into a YOLO folder (PROJE.md 13.3 steps 2-3, 6).

- Only annotated frames are used (multiples of the CVAT step); of those every `every_n_frames`-th.
- Empty frames are kept up to `max_empty_ratio` of the total (per video, seeded).
- Images are resized so the long side is <= `max_long_side` and saved as JPEG.
  Labels are normalized, so resizing does not change them.
- The split comes from ridesafe_split.json (video level, no leakage).
- Each video is extracted from its zip to <work>/_tmp/, processed, then deleted (disk budget).
  Run from the repo root (cv2 opens the video through a relative, ASCII path).
- Resumable: finished videos are recorded in <work>/.done/.

Output: <out_root>/work/<package.name>/{images,labels}/{train,val,test}/rs_<video>_<frame>.{jpg,txt}
Usage: python ml/scripts/extract_frames.py [--config ...] [--limit N]
"""
from __future__ import annotations

import argparse
import csv
import random
import shutil
import zipfile
from pathlib import Path

from common import (Box, class_ids, fail, imwrite_jpg, load_config, open_video, read_json,
                    require_dir, require_file, resolve, run_main, write_yolo, xyxy_to_yolo)

__version__ = "1.1.0"


def select_frames(frames: dict[str, list], start: int, stop: int, step: int, every_n: int,
                  max_empty_ratio: float, seed: int, video: str) -> list[int]:
    if every_n % step != 0:
        fail(f"every_n_frames ({every_n}) must be a multiple of the annotation step ({step})")
    if not 0 <= max_empty_ratio < 1:
        fail("max_empty_ratio must be in [0, 1)")
    candidates = [f for f in range(start, stop + 1, step) if f % every_n == 0]
    nonempty = [f for f in candidates if frames.get(str(f))]
    empty = [f for f in candidates if not frames.get(str(f))]
    allowed = int(max_empty_ratio / (1 - max_empty_ratio) * len(nonempty))
    rng = random.Random(f"{seed}:{video}")
    keep_empty = sorted(rng.sample(empty, min(allowed, len(empty))))
    return sorted(nonempty + keep_empty)


def every_n_for(fs: dict, split: str) -> int:
    """Sampling step of a split: optional `every_n_frames_by_split` overrides `every_n_frames`."""
    return int(fs.get("every_n_frames_by_split", {}).get(split, fs["every_n_frames"]))


def frame_boxes(recs: list[dict], width: int, height: int, cls: dict[str, int]) -> list[Box]:
    out: list[Box] = []
    for r in recs:
        cx, cy, bw, bh = xyxy_to_yolo(r["b"], width, height)
        out.append((cls[r["c"]], cx, cy, bw, bh))
    return out


def video_index(rs_dir: Path, videosets: list[str], patterns: list[str]) -> dict[str, tuple[Path, str]]:
    idx = {}
    for vs in videosets:
        for pat in patterns:
            zp = rs_dir / pat.format(videoset=vs)
            if not zp.is_file():
                continue
            with zipfile.ZipFile(zp) as z:
                for n in z.namelist():
                    if n.lower().endswith(".mp4"):
                        idx[Path(n).stem] = (zp, n)
    return idx


def process_video(mp4: Path, ann: dict, selected: list[int], split: str, work: Path,
                  cls: dict[str, int], fs: dict) -> list[dict]:
    import cv2

    cap = open_video(mp4)
    vw, vh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if (vw, vh) != (ann["width"], ann["height"]):
        print(f"WARNING {ann['video']}: video {vw}x{vh} != annotation {ann['width']}x{ann['height']}")
    want = set(selected)
    last = max(selected) if selected else -1
    rows = []
    f = 0
    while f <= last:
        if not cap.grab():
            print(f"WARNING {ann['video']}: video ended at frame {f}, expected up to {last}")
            break
        if f in want:
            ok, img = cap.retrieve()
            if not ok:
                print(f"WARNING {ann['video']}: could not decode frame {f}")
            else:
                h, w = img.shape[:2]
                s = fs["max_long_side"] / max(h, w)
                if s < 1:
                    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
                stem = f"rs_{ann['video']}_{f:06d}"
                boxes = frame_boxes(ann["frames"].get(str(f), []), ann["width"], ann["height"], cls)
                imwrite_jpg(work / "images" / split / f"{stem}.jpg", img, fs["jpeg_quality"])
                write_yolo(work / "labels" / split / f"{stem}.txt", boxes)
                rows.append({"image": stem, "video": ann["video"], "videoset": ann["videoset"],
                             "frame": f, "split": split, "n_boxes": len(boxes)})
        f += 1
    cap.release()
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--limit", type=int, default=None, help="process at most N videos (smoke test)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    rs, fs = cfg["ridesafe"], cfg["frame_sampling"]
    out_root = resolve(cfg["out_root"])
    rs_dir = require_dir(resolve(cfg["raw_root"]) / rs["dir"], "RideSafe-400 folder")
    split = read_json(require_file(resolve(rs["split_file"]), "Split file (run make_split.py first)"))
    ann_dir = require_dir(out_root / "interim" / "ridesafe" / "videos",
                          "Converted annotations (run convert_ridesafe.py first)")
    work = out_root / "work" / cfg["package"]["name"]
    done_dir = work / ".done"
    done_dir.mkdir(parents=True, exist_ok=True)
    cls = class_ids(cfg)
    idx = video_index(rs_dir, list(split["videosets"]), rs["video_zips"])
    index_csv = work / "frames_index.csv"
    fields = ["image", "video", "videoset", "frame", "split", "n_boxes"]
    if not index_csv.exists():
        with open(index_csv, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writeheader()

    todo = [v for v in split["videos"] if not (done_dir / v).exists()]
    n_done = len(split["videos"]) - len(todo)
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(todo)} videos to process ({n_done} already done)")
    for i, video in enumerate(todo, 1):
        if video not in idx:
            fail(f"Video {video} is in the split file but not in any video zip")
        ann = read_json(require_file(ann_dir / f"{video}.json", f"Annotation JSON of {video}"))
        sel = select_frames(ann["frames"], ann["start_frame"], ann["stop_frame"], ann["step"],
                            every_n_for(fs, split["videos"][video]["split"]), float(fs["max_empty_ratio"]),
                            int(cfg["split"]["seed"]), video)
        zp, member = idx[video]
        # Inside the project (no system temp); open_video() handles the non-ASCII repo path.
        tmp = work / "_tmp"
        tmp.mkdir(exist_ok=True)
        try:
            with zipfile.ZipFile(zp) as z:
                mp4 = Path(z.extract(member, tmp))
            rows = process_video(mp4, ann, sel, split["videos"][video]["split"], work, cls, fs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        with open(index_csv, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writerows(rows)
        (done_dir / video).touch()
        print(f"[{i}/{len(todo)}] {video}: {len(rows)} frames -> {split['videos'][video]['split']}")


if __name__ == "__main__":
    run_main(main)
