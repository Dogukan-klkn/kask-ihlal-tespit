"""Multi-frame plate consensus: wrong-plate vs correct reads under stricter READ rules (PLAN F8/F9).

Tracks are simulated from single-crop OCR reads (eval_ocr.py reads.jsonl):
  synth    synthetic Turkish motorcycle tracks (synth_tr_plates.py --tracks): one track = up to best_n
           crops of one plate at one width level; scene conditions shared within the track.
  rodosol  RodoSol test: the images of one plate at one sweep width form a track (different captures of
           the same plate; up to best_n). Brazilian format replaces the Turkish one (see below).
Every read goes through the edge's own code: read_crop (7.4-7.5) and consensus (7.6). For RodoSol the
validity check is the Brazilian analogue (AAA9999 / AAA9A99 with the edge's look-alike maps).

Policies (ml/configs/ocr.yaml -> consensus_sim.policies):
  conf_min / char_min   consensus_conf_min / char_conf_min of the edge consensus
  agree                 READ only if at least this many reads equal the consensus text, else PENDING
  agree_below_px        apply `agree` only to tracks narrower than this (None: always)
Outcome per track: correct (READ = truth), wrong (READ != truth: a wrong plate), manual (UNREADABLE or
PENDING: goes to manual review). PaddleOCR gives one confidence per text line, so "character"
confidence is the line confidence.

Writes consensus_sim.json in --out.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))
sys.path.insert(0, str(REPO / "ml" / "evaluate"))
sys.path.insert(0, str(REPO / "edge"))

import app.ocr.consensus as edge_consensus  # noqa: E402
from app.ocr.consensus import LineText, OcrBox, PlateRead, read_crop, read_lines  # noqa: E402
from app.ocr.plate_format import normalize, text_of  # noqa: E402
from common import load_config, resolve  # noqa: E402
from compare_line_methods import br_correct  # noqa: E402

__version__ = "1.2.0"
OVERLAP = 0.7  # decision 70 (ml/configs/ocr.yaml lines.overlap_min); only for whole-crop reads
BR_STRICT = re.compile(r"^([A-Z]{3}\d{4}|[A-Z]{3}\d[A-Z]\d{2})$")
PENDING = "PENDING"


# ---------- pure helpers (unit tested) ----------

def br_read(boxes: list[OcrBox], layout: str) -> PlateRead:
    """RodoSol analogue of read_crop: Brazilian position correction, None if not a valid plate."""
    chars = normalize([c for b in boxes for c in b.chars()])
    raw = text_of(chars)
    fixed = br_correct(raw, layout)
    if not BR_STRICT.match(fixed):
        return PlateRead(raw, None)
    return PlateRead(raw, tuple((c, conf) for c, (_, conf) in zip(fixed, chars)))


def agreement(reads: list[PlateRead], text: str) -> int:
    """Number of reads whose own (corrected) text equals `text`."""
    return sum(r.text == text for r in reads)


def decide(reads: list[PlateRead], width: float, pol: dict) -> tuple[str, str | None]:
    """Edge consensus with the policy's thresholds, then the agreement rule. -> (status, text)."""
    need = int(pol.get("agree") or 0)
    below = pol.get("agree_below_px")
    applies = need > 1 and (below is None or width < float(below))
    res = edge_consensus.consensus(reads, True, float(pol["conf_min"]), float(pol["char_min"]), 1)
    if res.status != edge_consensus.READ:
        return res.status, None
    if applies and agreement(reads, res.text) < need:
        return PENDING, None  # the edge reports this as UNREADABLE (decision 73); kept apart here to count it
    return res.status, res.text


def outcome(status: str, text: str | None, truth: str) -> str:
    if status == edge_consensus.READ:
        return "correct" if text == truth else "wrong"
    return "manual"


def plate_intervals(plates: list[list[str]], n: int, seed: int) -> dict:
    """95% intervals of the outcome rates, resampling whole plates (one plate gives a track per width)."""
    rng, acc = random.Random(seed), defaultdict(list)
    for _ in range(n):
        s = [o for p in rng.choices(plates, k=len(plates)) for o in p]
        for k in ("correct", "wrong", "manual"):
            acc[k].append(s.count(k) / len(s))
    return {k: [round(sorted(v)[int(0.025 * n)], 4), round(sorted(v)[int(0.975 * n)], 4)] for k, v in acc.items()}


# ---------- data ----------

def load_tracks(path: Path, kind: str, best_n: int) -> list[dict]:
    """-> [{key, width, truth, reads[PlateRead]}]."""
    groups = defaultdict(list)
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        boxes = [OcrBox(t, c, tuple(b)) for t, c, b, _ in r["ocr"]]
        if kind == "synth":
            key, width = r["group"], int(r["group"].rsplit("_w", 1)[1])
            pr = read_lines(*[LineText(b.text, b.conf) for b in boxes]) if len(boxes) == 2 else read_crop(boxes, OVERLAP)
        else:
            key = (r["group"], str(r["width"]))
            width = r["src_width"] if r["width"] == "orig" else int(r["width"])
            pr = br_read(boxes, r["layout"])
        groups[key].append((r["id"], width, r["truths"][0], pr))
    tracks = []
    for key, items in groups.items():
        items = sorted(items)[:best_n]
        tracks.append({"key": str(key), "width": max(i[1] for i in items), "truth": items[0][2],
                       "reads": [i[3] for i in items], "n": len(items)})
    return tracks


def width_bin(w: float, edges: list[int]) -> str:
    lo = max([e for e in edges if e <= w], default=0)
    return f">={lo}" if lo else f"<{edges[0]}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--reads", required=True, help="eval_ocr.py run folder")
    ap.add_argument("--kind", required=True, choices=["synth", "rodosol"])
    ap.add_argument("--min-reads", type=int, default=1, help="keep tracks with at least this many reads")
    ap.add_argument("--exclude-chars", default="", help="drop tracks whose true text has any of these "
                    "characters (RodoSol: Q, which Turkish plates do not use)")
    ap.add_argument("--policies", default="policies", help="policy table under consensus_sim (f9_policies: F9 A6 grid)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    sc = cfg["consensus_sim"]
    if args.kind == "rodosol":
        edge_consensus.is_valid = lambda t: bool(BR_STRICT.match(t))  # Brazilian format for the final check
    tracks = [t for t in load_tracks(resolve(args.reads) / "reads.jsonl", args.kind, int(sc["best_n"]))
              if t["n"] >= args.min_reads and not set(t["truth"]) & set(args.exclude_chars)]
    edges = [int(e) for e in sc["width_bins"]]
    res = {"script_version": __version__, "kind": args.kind, "reads": args.reads, "tracks": len(tracks),
           "min_reads": args.min_reads, "exclude_chars": args.exclude_chars,
           "reads_per_track": {str(k): sum(t["n"] == k for t in tracks) for k in range(1, int(sc["best_n"]) + 1)},
           "policies": {}}
    for name, pol in sc[args.policies].items():
        by = defaultdict(lambda: {"n": 0, "correct": 0, "wrong": 0, "manual": 0})
        plates = defaultdict(list)
        for t in tracks:
            st, txt = decide(t["reads"], t["width"], pol)
            o = outcome(st, txt, t["truth"])
            plates[t["truth"]].append(o)
            for b in ("all", width_bin(t["width"], edges)):
                by[b]["n"] += 1
                by[b][o] += 1
        res["policies"][name] = {"policy": pol, **{b: {**v, **{f"{k}_rate": round(v[k] / v["n"], 4)
                                                                for k in ("correct", "wrong", "manual")}}
                                                   for b, v in sorted(by.items())}, "ci95": plate_intervals(list(plates.values()), 2000, 0)}
    out = resolve(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "consensus_sim.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("tracks", len(tracks), res["reads_per_track"])
    for name, v in res["policies"].items():
        a = v["all"]
        print(f"{name:28s} correct {a['correct_rate']:.3f} wrong {a['wrong_rate']:.4f} ({a['wrong']}) manual {a['manual_rate']:.3f} ci {v['ci95']}")


if __name__ == "__main__":
    main()
