"""OCR evaluation on plate crops, with a plate-width sweep (PROJE.md 15.3, PLAN F8).

Pipeline per crop, as on the edge: PP-OCRv6 (det + rec) -> edge/app/ocr line merge (7.4) ->
normalise -> Turkish position correction (7.5, Turkish plates only). One crop = one reading; the
multi-frame consensus (7.6) is not part of this measurement.

Sets:
  rodosol  RodoSol-ALPR motorcycle test plates (two lines, Brazilian/Mercosur): raw reading scored,
           Turkish correction does not apply. --one-per-plate keeps one image per plate text.
  tr250    Turkish License Plate 250 (one line, real Turkish): scored before and after correction.
           Label fixes and exclusions from tr_plates_250_fixes.csv (decisions 67-69); alternatives
           (accept_alt) count as exact matches.

Size sweep: each crop is also shrunk to the configured plate widths, blurred and JPEG-compressed at
that size, then enlarged back to its source width (what an OCR sees of a small plate in a frame).

Speed (line modes): --batch B sends the line crops of several plates to the recognition model in one
call; --workers N runs N processes on interleaved shards (each with --threads CPU threads) and joins
their reads.jsonl. Exploratory runs use small seeded subsets (--sample, --widths).

Run in the OCR environment:  ml\\ocr\\.venv\\Scripts\\python ml/evaluate/eval_ocr.py --config ml/configs/ocr.yaml --out <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "edge"))

from common import fail, imread, load_config, require_file, resolve  # noqa: E402

__version__ = "1.7.0"
ORIG = "orig"


# ---------- pure helpers (unit tested) ----------

def norm_text(t: str) -> str:
    return "".join(c for c in t.upper() if c.isalnum())


def char_accuracy(pred: str, truth: str) -> float:
    """1 - Levenshtein distance / len(truth), floored at 0."""
    if not truth:
        return float(pred == truth)
    prev = list(range(len(truth) + 1))
    for i, p in enumerate(pred, 1):
        cur = [i]
        for j, t in enumerate(truth, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (p != t)))
        prev = cur
    return max(0.0, 1 - prev[-1] / len(truth))


def padded_box(x0, y0, x1, y1, pad, w, h):
    px, py = (x1 - x0) * pad, (y1 - y0) * pad
    return (max(0, int(round(x0 - px))), max(0, int(round(y0 - py))),
            min(w, int(round(x1 + px))), min(h, int(round(y1 + py))))


def degrade(crop, width: int, blur_sigma: float, jpeg_quality: int):
    """Shrink to `width` px, blur and JPEG-compress at that size, enlarge back to the source size."""
    import cv2
    h, w = crop.shape[:2]
    if width >= w:
        return crop
    small = cv2.resize(crop, (width, max(1, round(h * width / w))), interpolation=cv2.INTER_AREA)
    if blur_sigma > 0:
        small = cv2.GaussianBlur(small, (0, 0), blur_sigma)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
    small = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def preprocess(crop, mode: str, pc: dict):
    """PROJE.md 7.3 enhancement before OCR. mode: none | upscale | enhance (upscale + gray + CLAHE + sharpen)."""
    import cv2
    if mode == "none":
        return crop
    h, w = crop.shape[:2]
    mw = int(pc["min_width"])
    if w < mw:
        crop = cv2.resize(crop, (mw, max(1, round(h * mw / w))), interpolation=cv2.INTER_CUBIC)
    if mode == "upscale":
        return crop
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    g = cv2.createCLAHE(clipLimit=float(pc["clahe_clip"]), tileGridSize=(4, 4)).apply(g)
    a = float(pc["sharpen"])
    if a > 0:
        g = cv2.addWeighted(g, 1 + a, cv2.GaussianBlur(g, (0, 0), 1.0), -a, 0)
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def warp_quad(image, corners, out_w: int | None = None):
    """Rectify a plate from its 4 corners (TL, TR, BR, BL) with warpPerspective (PROJE.md 7.3)."""
    import cv2
    q = np.array(corners, dtype=np.float32)
    w = out_w or int(round(max(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[3]))))
    h = int(round(max(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[2] - q[1])) * w /
                  max(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[3]))))
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    return cv2.warpPerspective(image, cv2.getPerspectiveTransform(q, dst), (w, max(1, h)),
                               flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def text_angle(polys) -> float | None:
    """Median slope (degrees, image y down) of the top edges of the OCR text quadrilaterals."""
    a = [np.degrees(np.arctan2(q[1][1] - q[0][1], q[1][0] - q[0][0])) for q in polys if len(q) >= 2
         and q[1][0] - q[0][0] > 0]
    return float(np.median(a)) if a else None


def rotate(image, deg: float):
    """Rotate by -deg about the centre on an enlarged canvas (edge pixels replicated)."""
    import cv2
    h, w = image.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(round(w * cos + h * sin)), int(round(w * sin + h * cos))
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(image, m, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def apply_tr_fixes(stems: list[str], fixes: list[dict]) -> list[dict]:
    """File stems -> [{id, truths}] after renames, text fixes, exclusions and accepted alternatives."""
    by = defaultdict(list)
    for f in fixes:
        by[f["file_stem"]].append(f)
    unknown = set(by) - set(stems)
    if unknown:
        raise ValueError(f"fixes for unknown files: {sorted(unknown)}")
    out = []
    for s in stems:
        acts = by.get(s, [])
        if any(a["action"] == "exclude" for a in acts):
            continue
        text = s
        for a in acts:
            if a["action"] in ("rename_text", "fix_text"):
                text = a["value"]
        truths = [norm_text(text)] + [norm_text(a["value"]) for a in acts if a["action"] == "accept_alt"]
        original = norm_text(s)
        out.append({"id": s, "truths": truths, "original": original})
    return out


def drop_small_lines(boxes: list, ratio: float) -> list:
    """Drop text boxes much shorter than the tallest one (RodoSol: the city/country strip above the
    plate characters, which Turkish plates do not have). ratio <= 0 keeps all boxes."""
    if ratio <= 0 or not boxes:
        return boxes
    hmax = max(b.box[3] - b.box[1] for b in boxes)
    return [b for b in boxes if b.box[3] - b.box[1] >= ratio * hmax]


def group_lines(boxes: list[tuple], overlap_min: float) -> list[list[int]]:
    """Indices of xyxy boxes grouped into lines (decision 70): a box joins a line when its vertical
    overlap with a box on it, over the smaller height, is >= overlap_min. Lines top to bottom."""
    lines: list[list[int]] = []
    for i in sorted(range(len(boxes)), key=lambda i: (boxes[i][1] + boxes[i][3]) / 2):
        b = boxes[i]
        for line in lines:
            if any(min(b[3], boxes[j][3]) - max(b[1], boxes[j][1])
                   >= overlap_min * min(b[3] - b[1], boxes[j][3] - boxes[j][1]) for j in line):
                line.append(i)
                break
        else:
            lines.append([i])
    return lines


def two_line_rects(boxes: list[tuple], lines: list[list[int]], pad: float, w: int, h: int) -> list[tuple] | None:
    """Crop rectangles of the two tallest lines (top to bottom), grown by pad x line height; None if < 2 lines."""
    if len(lines) < 2:
        return None
    rect = []
    for line in lines:
        x0 = min(boxes[i][0] for i in line); y0 = min(boxes[i][1] for i in line)
        x1 = max(boxes[i][2] for i in line); y1 = max(boxes[i][3] for i in line)
        rect.append((x0, y0, x1, y1))
    rect = sorted(sorted(rect, key=lambda r: r[3] - r[1], reverse=True)[:2], key=lambda r: r[1] + r[3])
    out = []
    for x0, y0, x1, y1 in rect:
        p = pad * (y1 - y0)
        out.append((max(0, int(x0 - p)), max(0, int(y0 - p)), min(w, int(x1 + p + 1)), min(h, int(y1 + p + 1))))
    return out


def band_rects(bands: list, w: int, h: int) -> list[tuple]:
    """Full-width horizontal bands given as [top, bottom] shares of the crop height."""
    return [(0, max(0, int(t * h)), w, min(h, max(int(t * h) + 1, int(round(b * h))))) for t, b in bands]


def group_bootstrap(groups: list[str], hits: list[float], n: int, seed: int) -> list[float]:
    """95% interval of the mean of `hits`, resampling whole groups (e.g. one plate seen in many images)."""
    by = defaultdict(list)
    for g, h in zip(groups, hits):
        by[g].append(h)
    keys = list(by)
    sums = np.array([sum(by[k]) for k in keys])
    cnts = np.array([len(by[k]) for k in keys])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(n, len(keys)))
    means = sums[idx].sum(1) / cnts[idx].sum(1)
    return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]


def shard_rows(rows: list, shard: tuple[int, int] | None) -> list:
    """Interleaved shard k of n (rows k, k+n, ...); None keeps every row."""
    if not shard:
        return rows
    k, n = shard
    return rows[k::n]


def parse_shard(text: str | None) -> tuple[int, int] | None:
    if not text:
        return None
    k, n = (int(v) for v in text.split("/"))
    if not 0 <= k < n:
        raise ValueError(f"bad shard {text}: need k/n with 0 <= k < n")
    return k, n


def split_batch_ms(total_ms: float, sizes: list[int]) -> list[float]:
    """Share a batch call's time among its jobs by their number of line crops."""
    n = sum(sizes)
    return [total_ms * s / n if n else 0.0 for s in sizes]


# ---------- data ----------

def rodosol_items(cfg, one_per_plate: bool, limit: int | None, split: str = "test", sample: int | None = None,
                  seed: int = 0, shard: tuple[int, int] | None = None):
    rows = [r for r in csv.DictReader(open(resolve(cfg["out_root"]) / cfg["rodosol"]["index"], encoding="utf-8"))
            if r["type"] == "motorcycle" and r["split"] == split]
    if one_per_plate:
        seen, keep = set(), []
        for r in sorted(rows, key=lambda r: r["image"]):
            if r["text"] not in seen:
                seen.add(r["text"])
                keep.append(r)
        rows = keep
    if sample and sample < len(rows):
        import random
        rows = sorted(random.Random(f"rodosol-{split}-{seed}").sample(rows, sample), key=lambda r: r["image"])
    rows = shard_rows(rows[:limit] if limit else rows, shard)
    z = zipfile.ZipFile(require_file(resolve(cfg["raw_root"]) / cfg["rodosol"]["zip"], "RodoSol zip"))
    import cv2
    for r in rows:
        im = cv2.imdecode(np.frombuffer(z.read(r["image"]), np.uint8), cv2.IMREAD_COLOR)
        yield {"set": "rodosol", "id": r["image"].rsplit("/", 1)[-1], "group": r["text"], "layout": r["layout"],
               "truths": [r["text"]], "original": r["text"], "image": im,
               "box": tuple(int(r[k]) for k in ("x0", "y0", "x1", "y1")),
               "corners": [tuple(int(v) for v in pt.split(",")) for pt in r["corners"].split()]}


def tr250_ids(cfg) -> list[str]:
    """Plate ids after the label fixes (the 245 scored images)."""
    tc = cfg["tr_plates_250"]
    root = resolve(cfg["raw_root"]) / tc["dir"]
    fixes = list(csv.DictReader(open(resolve(tc["fixes"]), encoding="utf-8")))
    return [it["id"] for it in apply_tr_fixes(sorted(p.stem for p in (root / "images_with_texts").iterdir()), fixes)]


def tr250_items(cfg, limit: int | None, shard: tuple[int, int] | None = None, half: str = "all"):
    tc = cfg["tr_plates_250"]
    root = resolve(cfg["raw_root"]) / tc["dir"]
    imgs = {p.stem: p for p in (root / "images_with_texts").iterdir()}
    fixes = list(csv.DictReader(open(resolve(tc["fixes"]), encoding="utf-8")))
    items = apply_tr_fixes(sorted(imgs), fixes)
    if half != "all":  # decision 82: the test half stays closed until the final report
        from gate_tr250 import split_halves
        gc = cfg["tr250_gate"]
        keep = split_halves([it["id"] for it in items], int(gc["seed"]), int(gc["n_decision"]))[half]
        items = [it for it in items if it["id"] in keep]
    for it in shard_rows(items[:limit] if limit else items, shard):
        im = imread(imgs[it["id"]])
        h, w = im.shape[:2]
        y0, x0, y1, x1 = (float(v) for v in (root / "yolo_labels_and_bbox" / f"{it['id']}.txt").read_text().split(","))
        yield {"set": "tr250", "id": it["id"], "group": it["id"], "layout": "TR", "truths": it["truths"],
               "original": it["original"], "image": im, "box": (x0 * w, y0 * h, x1 * w, y1 * h)}


def synth_items(cfg, split: str, limit: int | None, shard: tuple[int, int] | None = None):
    """Synthetic Turkish motorcycle plate crops (synth_tr_plates.py); the crop is the whole image."""
    root = resolve(cfg["out_root"]) / cfg["synth"]["out"]
    index = root / ("tracks_index.csv" if split == "tracks" else "index.csv")
    rows = [r for r in csv.DictReader(open(require_file(index, "synthetic plate index"), encoding="utf-8"))
            if r["split"] == split]
    for r in shard_rows(rows[:limit] if limit else rows, shard):
        im = imread(root / split / f"{r['id']}.jpg")
        h, w = im.shape[:2]
        yield {"set": "synth", "id": r["id"], "group": r.get("track") or r["id"], "layout": r["format"], "truths": [r["text"]],
               "original": r["text"], "image": im, "box": (0, 0, w, h)}


# ---------- engine ----------

def short_path(p: Path) -> str:
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p.resolve()), buf, 1024) if os.name == "nt" else 0
    return buf.value if n else str(p.resolve())


def set_cache(ec: dict) -> None:
    cache = resolve(ec["cache"])
    cache.mkdir(parents=True, exist_ok=True)
    c = short_path(cache)
    os.environ.update(PADDLE_PDX_CACHE_HOME=c, HF_HOME=os.path.join(c, "hf"), MODELSCOPE_CACHE=os.path.join(c, "ms"),
                      PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")


def _common(ec: dict) -> dict:
    kw = {"device": ec["device"], "enable_mkldnn": bool(ec["enable_mkldnn"])}
    if ec.get("cpu_threads"):
        kw["cpu_threads"] = int(ec["cpu_threads"])
    return kw


def make_line_models(ec: dict, lc: dict):
    """Stand-alone detection (same parameters as the OCR pipeline) and recognition models.
    engine.rec_model_dir (optional) loads a fine-tuned recognition model exported for inference."""
    set_cache(ec)
    from paddleocr import TextDetection, TextRecognition
    det = TextDetection(model_name=ec["det_model"], **_common(ec), **lc["det"])
    rk = {"model_dir": short_path(resolve(ec["rec_model_dir"]))} if ec.get("rec_model_dir") else {}
    rec = TextRecognition(model_name=ec["rec_model"], **_common(ec), **rk)
    return det, rec


def make_engine(ec: dict):
    set_cache(ec)
    from paddleocr import PaddleOCR
    rk = {"text_recognition_model_dir": short_path(resolve(ec["rec_model_dir"]))} if ec.get("rec_model_dir") else {}
    return PaddleOCR(text_detection_model_name=ec["det_model"], text_recognition_model_name=ec["rec_model"],
                     use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
                     **_common(ec), **rk)


def ocr_boxes(engine, crop):
    """-> (edge OcrBox list, text quadrilaterals)."""
    from app.ocr.consensus import OcrBox
    res = engine.predict(crop)[0]
    boxes = [OcrBox(text=t, conf=float(s), box=tuple(float(v) for v in b))
             for t, s, b in zip(res["rec_texts"], res["rec_scores"], res["rec_boxes"])]
    polys = [[[round(float(x), 1), round(float(y), 1)] for x, y in q] for q in res["rec_polys"]]
    return boxes, polys


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--sets", nargs="+", default=["rodosol", "tr250"], choices=["rodosol", "tr250", "synth"])
    ap.add_argument("--synth-split", default="test", help="split of the synthetic set (tune / test)")
    ap.add_argument("--synth-out", default=None, help="override synth.out (e.g. interim/synth_tr_hard)")
    ap.add_argument("--tr250-half", default="decision", choices=["decision", "test", "all"],
                    help="TR250 half (decision 82); test/all only for the final report or to repeat older runs")
    ap.add_argument("--one-per-plate", action="store_true", help="RodoSol: one image per plate text")
    ap.add_argument("--no-sweep", action="store_true", help="only the original crop size")
    ap.add_argument("--widths", nargs="+", type=int, default=None, help="override eval.widths")
    ap.add_argument("--skip-orig", action="store_true", help="only the sweep widths, not the source size")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--prep", default=None, choices=["none", "upscale", "enhance"], help="override eval.preprocess")
    ap.add_argument("--lines", default="joint", choices=["joint", "split_fixed", "split_det", "whole"],
                    help="joint: OCR pipeline on the whole crop; split_*: cut a two-line crop into line crops "
                         "(fixed bands, or detected lines with fixed-band fallback) and run recognition only per line; "
                         "whole: recognition only on the whole crop (one-line plates)")
    ap.add_argument("--rec-model", default=None, help="override engine.rec_model (e.g. PP-OCRv6_server_rec)")
    ap.add_argument("--bands", default="auto", choices=["auto", "rodosol", "tr"],
                    help="fixed line bands: auto = Turkish for synth, RodoSol bands otherwise")
    ap.add_argument("--rodosol-split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--sample", type=int, default=None, help="RodoSol: random plates (seeded) after --one-per-plate")
    ap.add_argument("--rectify", default="none", choices=["none", "gt", "auto"],
                    help="gt: warp from RodoSol corners (upper bound of 7.3); auto: rotate by the OCR text angle and read again")
    ap.add_argument("--pad", type=float, default=None, help="override eval.crop_pad")
    ap.add_argument("--rec-model-dir", default=None, help="fine-tuned recognition model (inference export); set --rec-model to its base name")
    ap.add_argument("--batch", type=int, default=1, help="line modes: line crops per recognition call")
    ap.add_argument("--threads", type=int, default=None, help="CPU threads per process (Paddle cpu_threads)")
    ap.add_argument("--workers", type=int, default=1, help="processes on interleaved shards; reads are joined")
    ap.add_argument("--shard", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.workers > 1 and not args.shard:
        run_workers(args)
        return
    shard = parse_shard(args.shard)
    cfg = load_config(args.config)
    ev = cfg["eval"]
    if args.pad is not None:
        ev["crop_pad"] = args.pad
    if args.prep is not None:
        ev["preprocess"] = args.prep
    if args.widths:
        ev["widths"] = args.widths
    widths = [ORIG] + ([] if args.no_sweep else [int(w) for w in ev["widths"]])
    if args.skip_orig:
        widths = widths[1:]
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows_path = out / "reads.jsonl"
    if args.synth_out:
        cfg["synth"]["out"] = args.synth_out
    if args.rec_model:
        cfg["engine"]["rec_model"] = args.rec_model
    if args.rec_model_dir:
        cfg["engine"]["rec_model_dir"] = args.rec_model_dir
    if args.threads:
        cfg["engine"]["cpu_threads"] = args.threads
    (out / "run.json").write_text(json.dumps({"script_version": __version__, "args": vars(args), "engine": cfg["engine"], "eval": ev,
                                              "lines": cfg["lines"]}, indent=1), encoding="utf-8")
    if rows_path.exists():
        fail(f"{rows_path} exists; use a new --out folder")

    from app.ocr.consensus import read_crop
    from app.ocr.plate_format import normalize, text_of
    from app.ocr.consensus import LineText, merge_lines, OcrBox, read_lines
    overlap = float(cfg["lines"]["overlap_min"])  # decision 70

    if args.lines.startswith("split") and "tr250" in args.sets:
        fail("--lines split_* is for two-line plates: use --sets rodosol")
    lc = cfg["lines"]
    if args.lines == "joint":
        engine = make_engine(cfg["engine"])
    else:
        det_model, rec_model = make_line_models(cfg["engine"], lc)
    t0, n = time.perf_counter(), 0
    pending: list = []

    def flush(jobs: list) -> int:
        """Recognise the queued line crops in one call and write one row per job."""
        if not jobs:
            return 0
        t_b = time.perf_counter()
        outs = rec_model.predict([c for j in jobs for c in j[2]], batch_size=max(1, args.batch))
        shares = split_batch_ms((time.perf_counter() - t_b) * 1e3, [len(j[1]) for j in jobs])
        k = 0
        for (base, rects, _, src, prep_ms), share in zip(jobs, shares):
            o = outs[k:k + len(rects)]
            k += len(rects)
            boxes = [OcrBox(r["rec_text"], float(r["rec_score"]), tuple(float(v) for v in b)) for r, b in zip(o, rects)]
            polys = [[[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]] for b in rects]
            raw = text_of(normalize([ch for b in boxes for ch in b.chars()]))
            if base["set"] not in ("tr250", "synth"):
                corr = None
            elif len(boxes) == 2:  # two bands: the edge's line-by-line reading (decision 72)
                corr = read_lines(*[LineText(b.text, b.conf) for b in boxes]).text
            else:
                corr = read_crop(boxes, overlap).text
            rec = {**base, "raw": raw, "corrected": corr, "n_boxes": len(boxes), "n_kept": len(boxes),
                   "angle": None, "rotated": False, "lines": args.lines, "ms": round(prep_ms + share, 1), "line_src": src,
                   "batch": args.batch,
                   "ocr": [[b.text, round(b.conf, 4), [round(v, 1) for v in b.box], q] for b, q in zip(boxes, polys)]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        jobs.clear()
        return len(shares)

    with rows_path.open("w", encoding="utf-8") as f:
        for name in args.sets:
            items = (rodosol_items(cfg, args.one_per_plate, args.limit, args.rodosol_split, args.sample, int(ev["seed"]), shard)
                     if name == "rodosol" else synth_items(cfg, args.synth_split, args.limit, shard) if name == "synth"
                     else tr250_items(cfg, args.limit, shard, args.tr250_half))
            for it in items:
                h, w = it["image"].shape[:2]
                x0, y0, x1, y1 = padded_box(*it["box"], float(ev["crop_pad"]), w, h)
                crop = it["image"][y0:y1, x0:x1]
                if args.rectify == "gt" and it.get("corners"):
                    crop = warp_quad(it["image"], it["corners"])
                for width in widths:
                    if width != ORIG and width >= crop.shape[1]:
                        continue  # never enlarge: the source plate is already smaller than this width
                    c = crop if width == ORIG else degrade(crop, width, float(ev["blur_sigma"]), int(ev["jpeg_quality"]))
                    t_start = time.perf_counter()
                    img = preprocess(c, ev["preprocess"], ev["enhance"])
                    if args.lines != "joint":
                        ih, iw = img.shape[:2]
                        bands = ([[0.0, 1.0]] if args.lines == "whole"
                                 else lc["fixed_bands_tr"] if (args.bands == "tr" or (args.bands == "auto" and name == "synth"))
                                 else lc["fixed_bands"])
                        rects, src = band_rects(bands, iw, ih), ("whole" if args.lines == "whole" else "fixed")
                        if args.lines == "split_det":
                            dp = det_model.predict(img)[0]["dt_polys"]
                            db = [(float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max())) for q in dp]
                            if db and name == "rodosol":
                                hmax = max(b[3] - b[1] for b in db)
                                db = [b for b in db if b[3] - b[1] >= float(ev["rodosol_strip_ratio"]) * hmax]
                            r2 = two_line_rects(db, group_lines(db, float(lc["overlap_min"])), float(lc["line_pad"]), iw, ih)
                            if r2:
                                rects, src = r2, "det"
                        base = {"set": name, "id": it["id"], "group": it["group"], "layout": it["layout"],
                                "width": width, "src_width": crop.shape[1], "truths": it["truths"], "original": it["original"]}
                        pending.append((base, rects, [img[y0:y1, x0:x1] for x0, y0, x1, y1 in rects], src,
                                        (time.perf_counter() - t_start) * 1e3))
                        if sum(len(j[1]) for j in pending) >= args.batch:
                            n += flush(pending)
                        continue
                    else:
                        all_boxes, polys = ocr_boxes(engine, img)
                        angle = text_angle(polys)
                        rotated = False
                        if args.rectify == "auto" and angle is not None and abs(angle) >= float(ev["auto_min_deg"]):
                            all_boxes, polys = ocr_boxes(engine, rotate(img, angle))
                            rotated = True
                        boxes = drop_small_lines(all_boxes, float(ev["rodosol_strip_ratio"])) if name == "rodosol" else all_boxes
                        raw = text_of(normalize(merge_lines(boxes, overlap)))
                        corr = read_crop(boxes, overlap).text if name in ("tr250", "synth") else None
                    ms = (time.perf_counter() - t_start) * 1e3
                    rec = {"set": name, "id": it["id"], "group": it["group"], "layout": it["layout"],
                           "width": width, "src_width": crop.shape[1], "truths": it["truths"], "original": it["original"],
                           "raw": raw, "corrected": corr, "n_boxes": len(all_boxes), "n_kept": len(boxes),
                           "angle": None if angle is None else round(angle, 2), "rotated": rotated,
                           "lines": args.lines, "ms": round(ms, 1),
                           "ocr": [[b.text, round(b.conf, 4), [round(v, 1) for v in b.box], q]
                                   for b, q in zip(all_boxes, polys)]}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    n += 1
                if n and n % 500 < len(widths):
                    print(f"  {n} reads, {(time.perf_counter() - t0) / n * 1e3:.0f} ms/read", flush=True)
        n += flush(pending)
    print(f"{n} reads -> {rows_path} ({(time.perf_counter() - t0):.0f} s)")


def run_workers(args) -> None:
    """Run --workers processes on interleaved shards, then join their reads.jsonl into --out."""
    out = resolve(args.out)
    if (out / "reads.jsonl").exists():
        fail(f"{out / 'reads.jsonl'} exists; use a new --out folder")
    threads = args.threads or max(1, (os.cpu_count() or 2) // args.workers)
    argv, skip = [], False
    for a in sys.argv[1:]:
        if skip:
            skip = False
            continue
        if a in ("--workers", "--out", "--threads"):
            skip = True
            continue
        argv.append(a)
    t0 = time.perf_counter()
    (out / "shards").mkdir(parents=True, exist_ok=True)
    procs = []
    for k in range(args.workers):
        sub = out / "shards" / str(k)
        cmd = [sys.executable, __file__, *argv, "--shard", f"{k}/{args.workers}", "--threads", str(threads), "--out", str(sub)]
        log = open(out / "shards" / f"{k}.log", "w", encoding="utf-8")
        procs.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "OMP_NUM_THREADS": str(threads)}), log))
    codes = [p.wait() for p, _ in procs]
    for _, log in procs:
        log.close()
    if any(codes):
        fail(f"worker exit codes {codes}; see {out / 'shards'}/*.log")
    n = 0
    with (out / "reads.jsonl").open("w", encoding="utf-8") as f:
        for k in range(args.workers):
            for line in (out / "shards" / str(k) / "reads.jsonl").open(encoding="utf-8"):
                f.write(line)
                n += 1
    run = json.loads((out / "shards" / "0" / "run.json").read_text(encoding="utf-8"))
    run["args"].update(workers=args.workers, threads=threads, shard=None, out=args.out)
    (out / "run.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    print(f"{n} reads from {args.workers} workers -> {out / 'reads.jsonl'} ({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
