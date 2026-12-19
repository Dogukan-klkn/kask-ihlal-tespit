"""ByteTrack on cached raw detections, so tracking variants and frame rates need no new model run (PLAN F9).

Modes:
  edge       what edge/app/detector.py returns today (Ultralytics mode="track"): every class goes through the
             tracker, boxes are the Kalman estimates, detections without a confirmed track are dropped
  keep_all   same tracker, but the detector's own boxes are used and untracked detections stay (track id None)
  vehicles   only motorcycle / bicycle go through the tracker; the other classes are used as detected
"""
from __future__ import annotations

import numpy as np

MODES = ("edge", "keep_all", "vehicles")
VEHICLES = ("motorcycle", "bicycle")


def new_tracker(tracker_yaml: str = "bytetrack.yaml", overrides: dict | None = None):
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.utils import YAML, IterableSimpleNamespace
    from ultralytics.utils.checks import check_yaml
    return BYTETracker(IterableSimpleNamespace(**{**YAML.load(check_yaml(tracker_yaml)), **(overrides or {})}))


def track_frames(frames: list[dict], size: list[int], names: list[str], mode: str, tracker_yaml: str = "bytetrack.yaml",
                 overrides: dict | None = None) -> list[dict]:
    """frames: [{f, t, d: [[cls, conf, box], ...]}] -> same frames with [cls, conf, box, track_id]."""
    from ultralytics.engine.results import Boxes
    if mode not in MODES:
        raise ValueError(f"unknown tracking mode {mode!r}")
    trk, out = new_tracker(tracker_yaml, overrides), []
    for fr in frames:
        det = fr["d"]
        fed = [i for i, d in enumerate(det) if mode != "vehicles" or d[0] in VEHICLES]
        arr = np.array([[*det[i][2], det[i][1], names.index(det[i][0])] for i in fed], np.float32).reshape(-1, 6)
        rows = trk.update(Boxes(arr, (size[1], size[0])))
        ids = {fed[int(r[7])]: (int(r[4]), [float(v) for v in r[:4]]) for r in rows}
        if mode == "edge":
            if ids:
                d = [[det[i][0], det[i][1], box, tid] for i, (tid, box) in ids.items()]
            elif any(not t.is_activated for t in trk.tracked_stracks):
                d = []
            else:
                d = [[*x[:3], None] for x in det]
        else:
            d = [[*x[:3], ids[i][0] if i in ids else None] for i, x in enumerate(det)]
        out.append({"f": fr["f"], "t": fr["t"], "d": d})
    return out
