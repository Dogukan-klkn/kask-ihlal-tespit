"""Score line-level OCR predictions on the fine-tune test lines (decision 75, PLAN F8).

The fine-tune notebook predicts every test line image (base and fine-tuned recognition model) and writes
preds_<tag>.jsonl ({"path", "text", "score"} per line). This script joins the lines of each plate and
scores the plate the way the edge reads it:
  rodosol  upper + lower text; raw exact, and Brazilian position correction (the RodoSol analogue of 7.5,
           as in compare_line_methods.py); READ = a valid Brazilian plate after correction
  synth    the edge's read_lines (decision 72: Turkish zones known from the line split); READ = valid
Per set and plate width: exact match, READ rate and wrong plates among READ.
It also writes reads.jsonl in eval_ocr.py's format, so simulate_plate_consensus.py runs on the results.

Run locally or on Colab (pure Python):
  python ml/evaluate/score_line_preds.py --lines <pkg>/test_lines.csv --preds preds_ft.jsonl --out <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))
sys.path.insert(0, str(REPO / "edge"))

from app.ocr.consensus import LineText, OcrBox, read_lines  # noqa: E402
from app.ocr.plate_format import normalize, text_of  # noqa: E402
from compare_line_methods import br_correct  # noqa: E402
from simulate_plate_consensus import br_read  # noqa: E402

__version__ = "1.0.0"
WIDTH_ORDER = ["orig", "120", "90", "70", "55"]


def plate_reads(lines: list[dict], preds: dict[str, dict]) -> list[dict]:
    """Join line predictions per plate (set, plate_id, width) -> eval_ocr-style read rows."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in lines:
        groups[(r["set"], r["plate_id"], r["width"])].append(r)
    out = []
    for (kind, pid, width), rows in groups.items():
        rows = sorted(rows, key=lambda r: int(r["line"]))
        if any(r["path"] not in preds for r in rows):
            raise KeyError(f"missing prediction for plate {pid} at width {width}")
        texts = [(preds[r["path"]]["text"], float(preds[r["path"]]["score"])) for r in rows]
        boxes = [OcrBox(t, s, (0.0, float(i), 1.0, float(i + 1))) for i, (t, s) in enumerate(texts)]
        raw = text_of(normalize([c for b in boxes for c in b.chars()]))
        first = rows[0]
        if kind == "rodosol":
            fixed = br_correct(raw, first["layout"])
            read = br_read(boxes, first["layout"]).text
        else:
            fixed = None
            read = read_lines(*[LineText(t, s) for t, s in texts]).text
        out.append({"set": kind, "id": pid, "group": first["group"], "layout": first["layout"],
                    "width": width if width == "orig" else int(width), "src_width": int(first["src_width"]),
                    "truths": [first["truth"]], "original": first["truth"], "raw": raw, "format_fixed": fixed,
                    "corrected": read, "lines": "split_fixed",
                    "ocr": [[b.text, round(b.conf, 4), list(b.box), None] for b in boxes]})
    return out


def summarise(reads: list[dict]) -> dict:
    acc: dict = defaultdict(lambda: defaultdict(float))
    for r in reads:
        truth = r["truths"][0]
        for key in (f"{r['set']}|{r['width']}", f"{r['set']}|all"):
            a = acc[key]
            a["n"] += 1
            a["raw_exact"] += r["raw"] == truth
            if r["format_fixed"] is not None:
                a["format_exact"] += r["format_fixed"] == truth
            a["read"] += r["corrected"] is not None
            a["read_correct"] += r["corrected"] == truth
    out = {}
    for key, a in acc.items():
        n = a["n"]
        out[key] = {"n": int(n), "raw_exact": round(a["raw_exact"] / n, 4),
                    "format_exact": round(a["format_exact"] / n, 4) if key.startswith("rodosol") else None,
                    "read_rate": round(a["read"] / n, 4), "read_correct": round(a["read_correct"] / n, 4),
                    "wrong_among_read": round((a["read"] - a["read_correct"]) / a["read"], 4) if a["read"] else None}
    return out


def sort_key(key: str):
    kind, w = key.split("|")
    return kind, WIDTH_ORDER.index(w) if w in WIDTH_ORDER else len(WIDTH_ORDER)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lines", required=True, help="test_lines.csv of the fine-tune package")
    ap.add_argument("--preds", required=True, help="preds_<tag>.jsonl from the notebook")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    lines = list(csv.DictReader(open(args.lines, encoding="utf-8")))
    preds = {p["path"]: p for p in map(json.loads, open(args.preds, encoding="utf-8"))}
    reads = plate_reads(lines, preds)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "reads.jsonl").open("w", encoding="utf-8") as f:
        for r in reads:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = summarise(reads)
    (out / "summary.json").write_text(json.dumps({"script_version": __version__, "preds": args.preds, "summary": summary},
                                                 indent=1), encoding="utf-8")
    print(f"{'set|width':14s} {'n':>6s} {'raw':>7s} {'format':>7s} {'READ':>7s} {'correct':>8s} {'wrong/READ':>10s}")
    for key in sorted(summary, key=sort_key):
        s = summary[key]
        fmt = "" if s["format_exact"] is None else f"{s['format_exact']:.3f}"
        wr = "" if s["wrong_among_read"] is None else f"{s['wrong_among_read']:.3f}"
        print(f"{key:14s} {s['n']:6d} {s['raw_exact']:7.3f} {fmt:>7s} {s['read_rate']:7.3f} {s['read_correct']:8.3f} {wr:>10s}")


if __name__ == "__main__":
    main()
