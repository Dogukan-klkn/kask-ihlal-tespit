"""Contact sheets + an HTML form for labelling the view angle of RideSafe test videos (PROJE.md 13.4).

For every test video in ridesafe_split.json, `--frames` annotated frames are drawn evenly over the
video with the labelled motorcycle (orange) and plate (magenta) boxes, tiled into one JPEG.
index.html shows the sheets with rear / front / mixed buttons and produces the CSV text for
ml/configs/ridesafe_test_angles.csv (existing values are pre-selected).

Output (git-ignored): <out_root>/work/angle_preview/{index.html, <video>.jpg}
Videos are extracted one at a time to <out_root>/work/angle_preview/_tmp/ and deleted.
Run from the repo root: python ml/scripts/angle_preview.py [--config ...] [--frames 12]
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import shutil
import zipfile
from pathlib import Path

from common import (fail, imwrite_jpg, load_config, open_video, read_json, require_dir,
                    require_file, resolve, run_main)

__version__ = "1.0.0"

ANGLES = ("rear", "front", "mixed")
DRAW = {"motorcycle": (0, 160, 255), "plate": (255, 0, 255)}  # BGR


def pick_frames(annotated: list[int], n: int) -> list[int]:
    """n frames spread evenly over the sorted annotated frames (all of them if fewer)."""
    frames = sorted(annotated)
    if n <= 0:
        fail("--frames must be positive")
    if len(frames) <= n:
        return frames
    if n == 1:
        return [frames[len(frames) // 2]]
    return [frames[round(i * (len(frames) - 1) / (n - 1))] for i in range(n)]


def read_angles(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {r["video"]: r["angle"].strip() for r in csv.DictReader(f)}


def contact_sheet(mp4: Path, ann: dict, frames: list[int], cols: int, tile_w: int):
    import cv2
    import numpy as np

    want = set(frames)
    tiles = {}
    cap = open_video(mp4)
    f, last = 0, max(frames)
    while f <= last and cap.grab():
        if f in want:
            ok, img = cap.retrieve()
            if ok:
                for r in ann["frames"].get(str(f), []):
                    if r["c"] in DRAW:
                        x1, y1, x2, y2 = map(int, r["b"])
                        cv2.rectangle(img, (x1, y1), (x2, y2), DRAW[r["c"]], 4)
                s = tile_w / img.shape[1]
                img = cv2.resize(img, (tile_w, round(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
                cv2.putText(img, f"{f / 25:.1f}s", (8, 28), 0, 0.9, (255, 255, 255), 2)
                tiles[f] = img
        f += 1
    cap.release()
    if not tiles:
        fail(f"No frames could be read from {mp4.name}")
    imgs = [tiles[k] for k in sorted(tiles)]
    blank = np.zeros_like(imgs[0])
    imgs += [blank] * (-len(imgs) % cols)
    rows = [np.hstack(imgs[i:i + cols]) for i in range(0, len(imgs), cols)]
    return np.vstack(rows)


def write_html(out: Path, videos: list[str], current: dict[str, str], meta: dict[str, dict],
               csv_path: str = "ml/configs/ridesafe_test_angles.csv") -> None:
    cards = []
    for v in videos:
        m = meta[v]
        buttons = "".join(
            f'<label><input type="radio" name="{v}" value="{a}"{" checked" if current.get(v) == a else ""}> {a}</label> '
            for a in ANGLES)
        cards.append(
            f'<section><h2>{html.escape(v)}</h2>'
            f'<p class="meta">motosiklet track: {m["motor_tracks"]} · etiketli kare: {m["frames"]}</p>'
            f'<div class="choice">{buttons}</div>'
            f'<img src="{html.escape(v)}.jpg" loading="lazy" alt="{html.escape(v)}"></section>')
    page = f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>RideSafe test videoları — açı etiketi</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 24px; max-width: 1500px; }}
section {{ border-top: 1px solid #ccc; padding: 12px 0; }}
h2 {{ font-size: 16px; margin: 0 0 4px; }} .meta {{ color: #555; margin: 0 0 6px; font-size: 13px; }}
.choice {{ margin-bottom: 8px; font-size: 15px; }} .choice label {{ margin-right: 14px; }}
img {{ width: 100%; }} textarea {{ width: 100%; height: 300px; font-family: monospace; }}
#bar {{ position: sticky; top: 0; background: #fff; padding: 8px 0; border-bottom: 1px solid #ccc; }}
</style></head><body>
<h1>RideSafe test videoları — baskın görüş açısı</h1>
<p><b>rear</b>: motosikletlerin çoğu arkadan görünüyor (kamera uzaklaşan motosikletleri izliyor) ·
<b>front</b>: çoğu önden (yaklaşan) · <b>mixed</b>: belirgin bir çoğunluk yok.
Turuncu: etiketli motosiklet, mor: etiketli plaka. Karelerin sol üstünde videodaki zaman.</p>
<div id="bar"><span id="count"></span> <button onclick="makeCsv()">CSV oluştur</button>
<button onclick="download()">CSV indir</button></div>
{''.join(cards)}
<h2>{html.escape(csv_path)}</h2>
<textarea id="csv" readonly></textarea>
<script>
const VIDEOS = {json.dumps(videos)};
const VIDEOSET = {json.dumps({v: meta[v]["videoset"] for v in videos})};
function value(v) {{ const c = document.querySelector(`input[name="${{v}}"]:checked`); return c ? c.value : ""; }}
function makeCsv() {{
  const lines = ["video,videoset,angle"].concat(VIDEOS.map(v => `${{v}},${{VIDEOSET[v]}},${{value(v)}}`));
  document.getElementById("csv").value = lines.join("\\n") + "\\n";
  const done = VIDEOS.filter(v => value(v)).length;
  document.getElementById("count").textContent = `${{done}} / ${{VIDEOS.length}} etiketlendi`;
}}
function download() {{
  makeCsv();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([document.getElementById("csv").value], {{type: "text/csv"}}));
  a.download = "{Path(csv_path).name}"; a.click();
}}
document.addEventListener("change", makeCsv); makeCsv();
</script></body></html>
"""
    (out / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--frames", type=int, default=12)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--tile-width", type=int, default=480)
    args = ap.parse_args()
    cfg = load_config(args.config)
    rs = cfg["ridesafe"]
    out_root = resolve(cfg["out_root"])
    rs_dir = require_dir(resolve(cfg["raw_root"]) / rs["dir"], "RideSafe-400 folder")
    split = read_json(require_file(resolve(rs["split_file"]), "Split file"))
    ann_dir = require_dir(out_root / "interim" / "ridesafe" / "videos",
                          "Converted annotations (run convert_ridesafe.py first)")
    # one page per package version, so the v1 page stays untouched
    out = out_root / "work" / ("angle_preview" if cfg["package"]["name"] == "helmet6_v1"
                               else f"angle_preview_{cfg['package']['name']}")
    tmp = out / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)

    videos = sorted(v for v, m in split["videos"].items() if m["split"] == "test")
    zips = {}
    for vs in {split["videos"][v]["videoset"] for v in videos}:
        for pat in rs["video_zips"]:
            zp = require_file(rs_dir / pat.format(videoset=vs), f"Video zip of {vs}")
            with zipfile.ZipFile(zp) as z:
                for n in z.namelist():
                    if n.lower().endswith(".mp4"):
                        zips[Path(n).stem] = (zp, n)

    meta = {}
    try:
        for i, v in enumerate(videos, 1):
            if v not in zips:
                fail(f"Test video {v} not found in the video zips")
            ann = read_json(require_file(ann_dir / f"{v}.json", f"Annotation JSON of {v}"))
            annotated = [int(f) for f, recs in ann["frames"].items() if recs]
            frames = pick_frames(annotated, args.frames)
            zp, member = zips[v]
            with zipfile.ZipFile(zp) as z:
                mp4 = Path(z.extract(member, tmp))
            try:
                sheet = contact_sheet(mp4, ann, frames, args.cols, args.tile_width)
            finally:
                mp4.unlink(missing_ok=True)
            imwrite_jpg(out / f"{v}.jpg", sheet, 85)
            motors = {r["t"] for recs in ann["frames"].values() for r in recs if r["c"] == "motorcycle"}
            meta[v] = {"videoset": split["videos"][v]["videoset"], "motor_tracks": len(motors),
                       "frames": len(annotated)}
            print(f"[{i}/{len(videos)}] {v}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    write_html(out, videos, read_angles(resolve(rs["angles_file"])), meta, rs["angles_file"])
    print(f"Open {out / 'index.html'}")


if __name__ == "__main__":
    run_main(main)
