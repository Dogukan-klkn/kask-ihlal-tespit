"""Predict line images with a PP-OCR recognition model (decision 75); used by 03_finetune_ocr.ipynb.

Runs in its own process, so it does not depend on what the notebook kernel has already imported.
Writes one JSON row per line image: {"path", "text", "score"} (input of ml/evaluate/score_line_preds.py).

Run:  python ml/scripts/predict_ocr_lines.py --lines <pkg>/test_lines.csv --root <pkg> --out preds.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lines", required=True, help="CSV with a `path` column, relative to --root")
    ap.add_argument("--root", required=True)
    ap.add_argument("--model-name", default="PP-OCRv6_small_rec")
    ap.add_argument("--model-dir", default=None, help="fine-tuned inference export (default: the official model)")
    ap.add_argument("--device", default="gpu")
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    from paddleocr import TextRecognition

    paths = [r["path"] for r in csv.DictReader(open(args.lines, encoding="utf-8"))]
    kw = {"model_dir": args.model_dir} if args.model_dir else {}
    # oneDNN fails on PP-OCRv6 with paddlepaddle 3.3.1 (CPU only, see ml/configs/ocr.yaml)
    model = TextRecognition(model_name=args.model_name, device=args.device, enable_mkldnn=False, **kw)
    t0 = time.time()
    with open(args.out, "w", encoding="utf-8") as f:
        for i in range(0, len(paths), 1024):
            chunk = paths[i:i + 1024]
            results = model.predict([str(Path(args.root) / p) for p in chunk], batch_size=args.batch)
            if len(results) != len(chunk):
                raise RuntimeError(f"{len(results)} results for {len(chunk)} images")
            for p, r in zip(chunk, results):
                f.write(json.dumps({"path": p, "text": r["rec_text"], "score": float(r["rec_score"])}, ensure_ascii=False) + "\n")
    print(f"{len(paths)} lines in {time.time() - t0:.0f} s -> {args.out}")


if __name__ == "__main__":
    main()
