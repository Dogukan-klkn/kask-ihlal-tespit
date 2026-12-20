"""Run the edge's detector on recorded video and cache its raw output (PLAN F9, decision 85).

Every source frame goes through the model loaded by edge/app/detector.py (values from the camera config);
the frame time is the video time. eval_system.py picks the frames of a processing rate, runs the tracker and
feeds the edge's CameraPipeline, so rates, tracking and decision settings share one model run.
Not covered: uneven frame drops, stream damage and GPU sharing of the live system (F9 part B).

Test splits need --final: they are run once, with the chosen settings (decisions 56, 86).

Run with the edge environment:
  edge\\.venv\\Scripts\\python ml/evaluate/replay_edge.py --config ml/configs/system_eval.yaml --set helmet --split tune
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "edge"))

from common import fail, load_config, read_json, resolve  # noqa: E402

__version__ = "2.1.0"


def sample_frames(n_frames: int, src_fps: float, fps: float) -> list[int]:
    """Source frame indices processed at `fps` (never more often than the source)."""
    if fps >= src_fps:
        return list(range(n_frames))
    out, k = [], 0
    while (i := int(k * src_fps / fps + 1e-6)) < n_frames:
        out.append(i)
        k += 1
    return out


def helmet_clips(cfg: dict, split: str) -> list[str]:
    hc = cfg["helmet"]
    sel = hc["splits"][split]
    official = {r["video_id"]: r["Set"] for r in csv.DictReader(open(resolve(hc["official_split"]), encoding="utf-8-sig"))}
    with zipfile.ZipFile(resolve(hc["zip"])) as z:
        clips = sorted({n.split("/")[1] for n in z.namelist() if n.endswith(".jpg")})
    return [c for c in clips if c.rsplit("_", 1)[0] == sel["site"] and official[c] in sel["official"]]


def ridesafe_videos(cfg: dict, split: str) -> list[str]:
    rc = cfg["ridesafe"]
    vids = read_json(resolve(rc["split_file"]))["videos"]
    return sorted(v for v, m in vids.items() if m["split"] == rc["splits"][split])


def helmet_frames(cfg: dict, clip: str, fps: float):
    import cv2
    import numpy as np
    with zipfile.ZipFile(resolve(cfg["helmet"]["zip"])) as z:
        names = sorted((n for n in z.namelist() if n.startswith(f"part_4/{clip}/") and n.endswith(".jpg")),
                       key=lambda n: int(Path(n).stem))
        for i in sample_frames(len(names), cfg["helmet"]["fps"], fps):
            yield int(Path(names[i]).stem), i / cfg["helmet"]["fps"], cv2.imdecode(np.frombuffer(z.read(names[i]), np.uint8), 1)


def ridesafe_frames(cfg: dict, video: str, fps: float, tmp: Path):
    import os

    import cv2
    rc = cfg["ridesafe"]
    vs = read_json(resolve(rc["split_file"]))["videos"][video]["videoset"]
    mp4 = None
    for pat in rc["video_zips"]:
        with zipfile.ZipFile(resolve(rc["dir"]) / pat.format(videoset=vs)) as z:
            m = [n for n in z.namelist() if Path(n).stem == video]
            if m:
                mp4 = Path(z.extract(m[0], tmp))
                break
    if mp4 is None:
        fail(f"video {video} not found")
    cap = cv2.VideoCapture(os.path.relpath(mp4))  # relative: OpenCV cannot open the non-ASCII project path
    try:
        if not cap.isOpened():
            fail(f"cannot open {mp4}")
        want = set(sample_frames(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), rc["fps"], fps))
        i = 0
        while cap.grab():
            if i in want:
                ok, im = cap.retrieve()
                if ok:
                    yield i, i / rc["fps"], im
            i += 1
    finally:
        cap.release()
        mp4.unlink()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", required=True, choices=["helmet", "ridesafe"])
    ap.add_argument("--split", default="tune")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--imgsz", type=int, default=None, help="other inference size (A8); kept in its own folder")
    ap.add_argument("--final", action="store_true", help="needed for test splits")
    args = ap.parse_args()
    if args.split != "tune" and not args.final:
        fail("test splits are run once with the chosen settings: add --final")
    from app.config import load_config as load_edge
    from app.detector import YoloDetector

    cfg = load_config(args.config)
    ecfg = load_edge(resolve(cfg["edge_config"]), env={"CAM01_API_KEY": "offline"})
    out = resolve(cfg["out"]) / "raw" / (f"{args.set}_{args.split}" + (f"_{args.imgsz}" if args.imgsz else ""))
    fps = cfg[args.set]["fps"]
    out.mkdir(parents=True, exist_ok=True)
    sources = helmet_clips(cfg, args.split) if args.set == "helmet" else ridesafe_videos(cfg, args.split)
    tmp = out / "_tmp"
    det = YoloDetector(ecfg.model, resolve(ecfg.model.detector))  # contract check; no tracker state is used
    precision = {"quantize": 16} if ecfg.model.half else {}
    total, t_det = 0, 0.0
    for k, src in enumerate(sources[:args.limit], 1):
        path = out / f"{src}.json.gz"
        if path.exists():
            continue
        frames, size = [], None
        it = helmet_frames(cfg, src, fps) if args.set == "helmet" else ridesafe_frames(cfg, src, fps, tmp)
        for f, t, im in it:
            size = [im.shape[1], im.shape[0]]
            t0 = time.perf_counter()
            b = det.model.predict(im, imgsz=args.imgsz or ecfg.model.imgsz, conf=ecfg.model.det_conf, verbose=False, **precision)[0].boxes
            t_det += time.perf_counter() - t0
            total += 1
            frames.append({"f": f, "t": round(t, 4),
                           "d": [[det.names[int(c)], round(s, 5), [round(v, 2) for v in box]]
                                 for c, s, box in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]})
        part = path.with_suffix(".part")
        with gzip.open(part, "wt", encoding="utf-8") as g:
            json.dump({"source": src, "set": args.set, "fps": fps, "size": size, "names": det.names, "frames": frames}, g)
        part.replace(path)
        if k % 10 == 0 or k == len(sources):
            print(f"{k}/{len(sources)} {src}: {total} frames, {t_det / max(total, 1) * 1e3:.1f} ms/frame", flush=True)
    (out / "run.json").write_text(json.dumps({"script_version": __version__, "args": vars(args), "sources": len(sources),
                                              "model": ecfg.model.model_dump()}, indent=1), encoding="utf-8")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
