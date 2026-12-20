"""Live edge run vs the same video processed from file (PLAN F9, B3).

Live side: the edge's measurement log (edge/app/measure.py) of a camera fed with a looped video.
File side: the detector runs once on that video; the frames the live system processed are picked by their
capture times, looped the same way, and go through tracking, association and the rule with the configuration
stored in the log; the repeat rule runs inside the edge's pipeline when that configuration has it (decision 92),
and only there. So rate and frame drops are the live ones; stream compression and timing jitter are not.
When the log has the stream time of each frame (stream_ms, edge c662733), the video frame comes from it and only
a whole-frame offset is searched; older logs map capture times to the video.

The position of the video at the start of the log is not recorded. It is found from the
number of detections per frame, which the log has: every offset within one loop is tried in steps of an eighth of a
frame (a whole frame with stream_ms) and the one with the smallest mean difference is kept. With --pub-start the
start of the publisher gives a second estimate, printed for comparison. Events play no part in it. Two events agree when they are at most
--tolerance seconds apart and their vehicle boxes overlap (IoU >= match.iou_min); each is used once.
As a reference the live run is also compared with itself shifted by one loop: two passes of the same video already
differ, and the file cannot be expected to agree better than that.

Run:  edge\\.venv\\Scripts\\python ml/evaluate/compare_live.py --config ml/configs/system_eval.yaml --log <CAM-0x.jsonl> --video samples/cam02.mp4
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_system import decide, edge_config, iou, load_config, prepare, resolve  # noqa: E402

__version__ = "1.1.0"


# ---------- pure helpers (unit tested) ----------

def pair_events(a: list[dict], b: list[dict], tolerance: float, iou_min: float, shift: float = 0.0) -> int:
    """Number of one-to-one agreements between two event lists ({t, box}); b's times are moved by `shift`."""
    cand = sorted((abs(x["t"] - y["t"] - shift), i, j) for i, x in enumerate(a) for j, y in enumerate(b)
                  if abs(x["t"] - y["t"] - shift) <= tolerance and iou(x["box"], y["box"]) >= iou_min)
    used_a, used_b = set(), set()
    for _, i, j in cand:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
    return len(used_a)


def source_index(t: float, offset: float, duration: float, n: int) -> int:
    """Frame of a looped video shown at time t."""
    return min(n - 1, int(((t + offset) % duration) / duration * n))


def find_offset(times: list[float], counts: list[int], video_counts: list[int], fps: float, parts: int = 8) -> tuple[float, float]:
    """(offset, mean absolute difference in detections per frame) of the best alignment; middle of equally good ones."""
    n = len(video_counts)
    t, c, v = np.asarray(times), np.asarray(counts), np.asarray(video_counts)
    diff = [float(np.abs(v[((t + k / parts / fps) * fps + 1e-9).astype(int) % n] - c).mean()) for k in range(n * parts)]
    best = min(diff)
    k = diff.index(best)
    end = k
    while end + 1 < len(diff) and diff[end + 1] <= best + 1e-9:
        end += 1
    return (k + end) / 2 / parts / fps, best


# ---------- data ----------

def read_log(path: Path, warmup: float) -> tuple[dict, list[float], list[int], list[dict], list, int]:
    run, frames, counts, events, stream, repeats = None, [], [], [], [], 0
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r["type"] == "run":
            run = r
        elif r["type"] == "frame":
            frames.append(r["captured_wall"])
            counts.append(r["detections"])
            stream.append(r.get("stream_ms"))
        elif r["type"] == "repeat":
            repeats += 1
        elif r["type"] == "event":
            events.append({"t": r["captured_wall"], "box": r["vehicle_box"], "riders": r["rider_count"], "violators": r["violator_count"]})
    t0 = frames[0]
    run = {**run, "t0": t0}
    return run, [f - t0 for f in frames], counts, [{**e, "t": e["t"] - t0} for e in events if e["t"] - t0 >= warmup], stream, repeats


def video_detections(cfg: dict, video: Path) -> dict:
    """Raw detections of every frame of the video (cached)."""
    path = resolve(cfg["out"]) / "raw" / "live" / f"{video.stem}.json.gz"
    if not path.exists():
        import cv2
        from app.detector import YoloDetector
        e = edge_config(cfg, 15)
        det = YoloDetector(e.model, resolve(e.model.detector))
        cap, frames = cv2.VideoCapture(os.path.relpath(video)), []
        fps = cap.get(cv2.CAP_PROP_FPS)
        while True:
            ok, im = cap.read()
            if not ok:
                break
            b = det.model.predict(im, imgsz=e.model.imgsz, conf=e.model.det_conf, quantize=16, verbose=False)[0].boxes
            frames.append([[det.names[int(c)], s, box] for c, s, box in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())])
            size = [im.shape[1], im.shape[0]]
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as g:
            json.dump({"fps": fps, "size": size, "names": det.names, "frames": frames}, g)
    with gzip.open(path, "rt", encoding="utf-8") as g:
        return json.load(g)


def file_events(raw: dict, times: list[float], index: list[int], ecfg, repeats: bool) -> list[dict]:
    from tracking import track_frames
    frames = [{"f": k, "t": t, "d": raw["frames"][i]} for k, (t, i) in enumerate(zip(times, index))]
    cache = {"size": raw["size"], "frames": track_frames(frames, raw["size"], raw["names"], "vehicles")}
    prep = prepare(cache, ecfg)
    ev = decide(cache, prep, ecfg, repeats=repeats)
    return [{"t": e["t"], "box": prep["tracks"][e["track"]][e["f"]]["box"]} for e in ev]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--tolerance", type=float, default=0.5)
    ap.add_argument("--warmup", type=float, default=30.0)
    ap.add_argument("--pub-start", help="file with the publisher start (epoch seconds), for a second offset estimate")
    ap.add_argument("--keyframe", type=float, default=1.0, help="keyframe interval of the stream in seconds")
    args = ap.parse_args()
    cfg = load_config(args.config)
    run, times, counts, live, stream, dropped = read_log(resolve(args.log), args.warmup)
    raw = video_detections(cfg, resolve(args.video))
    dur = len(raw["frames"]) / raw["fps"]
    lc, m = run["config"], float(cfg["match"]["iou_min"])
    keys = set(type(edge_config(cfg, 15).decision).model_fields)
    rep = "repeat_gap_seconds" in lc["decision"]
    ecfg = edge_config(cfg, lc["camera"]["target_fps"], {k: v for k, v in lc["decision"].items() if k in keys}, lc["association"])
    n, fps = len(raw["frames"]), raw["fps"]
    vcounts = [len(x) for x in raw["frames"]]

    k0 = next(i for i, t in enumerate(times) if t >= args.warmup)
    by_stream = all(s is not None for s in stream)
    if by_stream:  # a whole-frame offset on the stream time
        pos = [s / 1000 for s in stream]
        offset, count_diff = find_offset(pos[k0:], counts[k0:], vcounts, fps, parts=1)
        index = [int(round((p + offset) * fps)) % n for p in pos]
    else:
        offset, count_diff = find_offset(times[k0:], counts[k0:], vcounts, fps)
        index = [source_index(t, offset, dur, n) for t in times]
    expected = None
    if args.pub_start and by_stream:
        joined = run["t0"] - float(resolve(args.pub_start).read_text().strip())
        expected = round((round(joined / args.keyframe) * args.keyframe) % dur, 2)
    file = [e for e in file_events(raw, times, index, ecfg, rep) if e["t"] >= args.warmup]
    both = pair_events(live, file, args.tolerance, m)
    span = times[-1]
    a = [e for e in live if e["t"] < span - dur]
    b = [e for e in live if e["t"] >= args.warmup + dur]
    self_pairs = pair_events(b, a, args.tolerance, m, shift=dur)
    res = {"script_version": __version__, "log": args.log, "video": args.video, "repeat_rule": rep, "live_repeats_dropped": dropped, "by_stream_time": by_stream, "offset": round(offset % dur, 2),
           "offset_from_publisher": expected, "count_diff": round(count_diff, 3),
           "live": len(live), "file": len(file), "both": both, "live_found_in_file": round(both / max(1, len(live)), 4), "file_found_live": round(both / max(1, len(file)), 4),
           "live_vs_previous_loop": round(2 * self_pairs / max(1, len(a) + len(b)), 4), "agreement": round(2 * both / max(1, len(live) + len(file)), 4)}
    print(json.dumps(res, indent=1))
    (resolve(cfg["out"]) / f"live_{resolve(args.log).parent.name}_{Path(args.log).stem}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
