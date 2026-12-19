"""Approval gate of a fine-tuned OCR model on the TR250 decision half (decisions 82-83, PLAN F8).

TR250 is split once, by a fixed seed, into a decision half and a test half (ml/configs/ocr.yaml ->
tr250_gate). A candidate model is accepted or rejected on the decision half only. The test half is for the
final report: this script prints it only with --half test, and eval_ocr.py reads only the decision half
unless told otherwise.

Gate (single crop at source size, one read per plate):
  1. correct READs of the candidate >= correct READs of the stock model, and
  2. wrong READs with confidence >= conf_min: candidate <= stock model.
Read confidence = lowest line confidence of the read (PaddleOCR gives one confidence per text line).
Only counts are printed, never plate texts (decision 67).

Run:  ml\\ocr\\.venv\\Scripts\\python ml/evaluate/gate_tr250.py --config ml/configs/ocr.yaml --base <run> [--candidate <run>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "scripts"))

from common import fail, load_config, resolve  # noqa: E402

__version__ = "1.0.0"
ORIG = "orig"


def split_halves(ids: list[str], seed: int, n_decision: int) -> dict[str, set[str]]:
    """Seeded random split of the plate ids; independent of the input order."""
    order = sorted(ids)
    if len(set(order)) != len(order):
        raise ValueError("duplicate plate ids")
    if not 0 < n_decision < len(order):
        raise ValueError("n_decision must leave both halves non-empty")
    dec = set(random.Random(f"tr250-gate-{seed}").sample(order, n_decision))
    return {"decision": dec, "test": set(order) - dec}


def fingerprint(ids: set[str]) -> str:
    """Checks that the split has not changed without writing plate texts into the repo."""
    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()[:16]


def read_conf(row: dict) -> float:
    return min((b[1] for b in row["ocr"]), default=0.0)


def score(rows: list[dict], conf_min: float) -> dict:
    read = [r for r in rows if r["corrected"]]
    wrong = [r for r in read if r["corrected"] not in r["truths"]]
    n, ok = len(rows), len(read) - len(wrong)
    return {"n": n, "read": len(read), "correct": ok, "wrong": len(wrong),
            "wrong_conf": sum(read_conf(r) >= conf_min for r in wrong),
            "correct_rate": round(ok / n, 4) if n else None,
            "wrong_among_read": round(len(wrong) / len(read), 4) if read else None}


def gate(base: dict, cand: dict) -> dict:
    if base["n"] != cand["n"]:
        raise ValueError("base and candidate were scored on different plates")
    c1 = cand["correct"] >= base["correct"]
    c2 = cand["wrong_conf"] <= base["wrong_conf"]
    return {"correct_not_lower": c1, "confident_wrong_not_higher": c2, "passed": c1 and c2}


def load_rows(run: str, ids: set[str], width) -> list[dict]:
    rows = [json.loads(x) for x in (resolve(run) / "reads.jsonl").open(encoding="utf-8")]
    rows = [r for r in rows if r["set"] == "tr250" and str(r["width"]) == str(width) and r["id"] in ids]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--base", required=True, help="eval_ocr.py run folder of the stock model")
    ap.add_argument("--candidate", default=None, help="run folder of the fine-tuned model")
    ap.add_argument("--half", default="decision", choices=["decision", "test"],
                    help="test: final report only, after the model decision")
    args = ap.parse_args()
    cfg = load_config(args.config)
    gc = cfg["tr250_gate"]
    from eval_ocr import tr250_ids
    halves = split_halves(tr250_ids(cfg), int(gc["seed"]), int(gc["n_decision"]))
    fp = fingerprint(halves["decision"])
    if gc.get("fingerprint") and fp != gc["fingerprint"]:
        fail(f"TR250 split changed: fingerprint {fp}, config has {gc['fingerprint']}")
    ids = halves[args.half]
    print(f"half {args.half}: {len(ids)} plates (decision fingerprint {fp})")
    res = {}
    for width in [ORIG] + list(cfg["eval"]["widths"]):
        for tag, run in (("base", args.base), ("candidate", args.candidate)):
            rows = load_rows(run, ids, width) if run else []
            if rows:
                res[(tag, width)] = s = score(rows, float(gc["conf_min"]))
                print(f"{tag:9s} {width!s:>4s} {json.dumps(s)}")
    if res[("base", ORIG)]["n"] != len(ids):
        fail("the base run does not cover the whole half")
    if args.candidate:
        g = gate(res[("base", ORIG)], res[("candidate", ORIG)])
        print(("GATE " if args.half == "decision" else "test half (no gate) ") + json.dumps(g))


if __name__ == "__main__":
    main()
