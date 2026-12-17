"""Compare line-merge rules for two-line plates on saved OCR boxes (PROJE.md 7.4, PLAN F8).

The former edge rule (before decision 70) put a box on a line when its vertical centre lay inside the
vertical span of a box already on that line. On tilted plates the two text boxes overlap vertically and
the lower line can join the upper one ("6235PYM"). Options measured here:
  edge             that former rule (kept here as centre_span_lines to reproduce the comparison; the edge
                   now uses overlap@0.7, decision 70)
  overlap@t        join when vertical overlap / smaller box height >= t
  slope            rotate box quadrilaterals by the median text angle, then apply the edge rule
Option "rectify before OCR" needs new OCR runs (eval_ocr.py --rectify gt|auto); --compare-runs scores
those against a baseline run with the edge rule.

Reads eval_ocr.py reads.jsonl files (v1.1.0+, with "ocr" geometry). Writes merge_options.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))
sys.path.insert(0, str(REPO / "edge"))

from app.ocr.consensus import OcrBox  # noqa: E402
from app.ocr.plate_format import normalize, text_of  # noqa: E402
from common import load_config, resolve  # noqa: E402
from eval_ocr import drop_small_lines, text_angle  # noqa: E402

__version__ = "1.0.0"


def _join(lines: list[list[OcrBox]]) -> str:
    chars = []
    for line in lines:
        for b in sorted(line, key=lambda b: b.box[0]):
            chars.extend(b.chars())
    return text_of(normalize(chars))


def merge_overlap(boxes: list[OcrBox], thr: float) -> str:
    """Join a line when vertical overlap / min(height) with any box on it is >= thr."""
    lines: list[list[OcrBox]] = []
    for b in sorted(boxes, key=lambda b: (b.box[1] + b.box[3]) / 2):
        for line in lines:
            if any(min(b.box[3], o.box[3]) - max(b.box[1], o.box[1])
                   >= thr * min(b.box[3] - b.box[1], o.box[3] - o.box[1]) for o in line):
                line.append(b)
                break
        else:
            lines.append([b])
    return _join(lines)


def deskew_boxes(boxes: list[OcrBox], polys: list, deg: float | None) -> list[OcrBox]:
    """Axis-aligned boxes of the quadrilaterals rotated by -deg (text made horizontal)."""
    if not deg:
        return boxes
    t = np.radians(-deg)
    rot = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    out = []
    for b, q in zip(boxes, polys):
        p = np.asarray(q, dtype=float) @ rot.T
        out.append(OcrBox(b.text, b.conf, (p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()), b.char_confs))
    return out


def centre_span_lines(boxes: list[OcrBox]) -> list:
    """Former edge merge_lines (before decision 70): a box joins a line when its vertical centre lies
    inside the vertical span of a box already on that line. Lines top to bottom, boxes left to right."""
    lines: list[list[OcrBox]] = []
    for b in sorted(boxes, key=lambda b: (b.box[1] + b.box[3]) / 2):
        cy = (b.box[1] + b.box[3]) / 2
        for line in lines:
            if any(o.box[1] <= cy <= o.box[3] for o in line):
                line.append(b)
                break
        else:
            lines.append([b])
    return [c for line in lines for b in sorted(line, key=lambda b: b.box[0]) for c in b.chars()]


merge_lines = centre_span_lines


def merge_slope(boxes: list[OcrBox], polys: list) -> str:
    return text_of(normalize(merge_lines(deskew_boxes(boxes, polys, text_angle(polys)))))


def merge_edge(boxes: list[OcrBox]) -> str:
    return text_of(normalize(merge_lines(boxes)))


def is_line_swap(pred: str, truth: str) -> bool:
    """Wrong only in order: same characters as the truth (a merge/order failure, not a misread)."""
    return pred != truth and sorted(pred) == sorted(truth)


def tally(base: list[bool], new: list[bool]) -> dict:
    b, n = np.array(base), np.array(new)
    return {"n": len(b), "exact_base": round(float(b.mean()), 4), "exact_new": round(float(n.mean()), 4),
            "fixed": int((~b & n).sum()), "broken": int((b & ~n).sum())}


def load_reads(folder: Path, strip_ratio: float) -> list[dict]:
    rows = []
    for line in (folder / "reads.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r["set"] != "rodosol":
            continue
        pairs = [(OcrBox(t, c, tuple(b)), q) for t, c, b, q in r["ocr"]]
        kept = drop_small_lines([p[0] for p in pairs], strip_ratio)
        keep_ids = {id(b) for b in kept}
        r["boxes"] = [b for b, _ in pairs if id(b) in keep_ids]
        r["polys"] = [q for b, q in pairs if id(b) in keep_ids]
        rows.append(r)
    return rows


def by_width(rows, base_fn, new_fn) -> dict:
    out = {}
    groups = defaultdict(list)
    for r in rows:
        groups[str(r["width"])].append(r)
    for w, rs in list(groups.items()) + [("all", rows)]:
        truth = [r["truths"][0] for r in rs]
        out[w] = tally([base_fn(r) == t for r, t in zip(rs, truth)], [new_fn(r) == t for r, t in zip(rs, truth)])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True, help="ml/configs/ocr.yaml")
    ap.add_argument("--reads", required=True, help="baseline eval_ocr.py run folder")
    ap.add_argument("--compare-runs", nargs="*", default=[], help="rectified runs scored against --reads")
    ap.add_argument("--overlap", nargs="+", type=float, default=[0.3, 0.5, 0.7])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    strip = float(cfg["eval"]["rodosol_strip_ratio"])
    base = load_reads(resolve(args.reads), strip)
    edge = lambda r: merge_edge(r["boxes"])  # noqa: E731
    res = {"script_version": __version__, "baseline": args.reads,
           "line_swaps_edge": sum(is_line_swap(edge(r), r["truths"][0]) for r in base), "options": {}}
    for t in args.overlap:
        res["options"][f"overlap@{t}"] = by_width(base, edge, lambda r, t=t: merge_overlap(r["boxes"], t))
    res["options"]["slope"] = by_width(base, edge, lambda r: merge_slope(r["boxes"], r["polys"]))
    res["line_swaps_after"] = {
        **{f"overlap@{t}": sum(is_line_swap(merge_overlap(r["boxes"], t), r["truths"][0]) for r in base) for t in args.overlap},
        "slope": sum(is_line_swap(merge_slope(r["boxes"], r["polys"]), r["truths"][0]) for r in base)}
    key = lambda r: (r["id"], str(r["width"]))  # noqa: E731
    bmap = {key(r): r for r in base}
    for d in args.compare_runs:
        rows = [r for r in load_reads(resolve(d), strip) if key(r) in bmap]
        pairs = [(bmap[key(r)], r) for r in rows]
        name = "rectify:" + Path(d).name
        res["options"][name] = by_width([b for b, _ in pairs], edge, lambda r, m={id(b): n for b, n in pairs}: edge(m[id(r)]))
        res["line_swaps_after"][name] = sum(is_line_swap(edge(n), n["truths"][0]) for _, n in pairs)
        res["options"][name + "+slope"] = by_width(
            [b for b, _ in pairs], edge, lambda r, m={id(b): n for b, n in pairs}: merge_slope(m[id(r)]["boxes"], m[id(r)]["polys"]))
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "merge_options.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({"line_swaps_edge": res["line_swaps_edge"], "line_swaps_after": res["line_swaps_after"],
                      **{k: v["all"] for k, v in res["options"].items()}}, indent=1))


if __name__ == "__main__":
    main()
