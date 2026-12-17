"""Synthetic Turkish motorcycle plates (PROJE.md 13.2 f, PLAN F8).

Layout from the official drawings: Araçların Satış, Devir ve Tescil Hizmetlerinin Yürütülmesi Hakkında
Yönetmelik, Madde 33(1)(b)(1) (motorcycle plate 15x24 cm), 33(1)(b)(3) and the Ek-5 drawings of the
240 mm x 150 mm plates, Madde 34(1) (letter/digit groups), Madde 35 (colours, TR band, QR code).
  - plate 240 mm wide x 150 mm high, 5 mm border; two lines of 50 mm high characters, 20 mm apart,
    15-65 mm and 85-135 mm from the top;
  - top line: province code (2 digits) + letter group; bottom line: digit group;
  - digits 28 mm wide, letters 35 mm wide, 8 mm between characters, per-format margins (config);
  - letters A-Z without Q, W, X (Ek character sheet); black on white (private vehicles).
The TR band position on motorcycle plates is not shown in the drawings: off by default (config).

Each sample is a plate crop like a detector crop: perspective + rotation, a random background margin,
then photometric damage (blur, noise, glare, dirt, low resolution, JPEG). Splits use separate seeds.

Writes <out>/<split>/<id>.jpg and <out>/index.csv (id, split, text, line1, line2, format, width, height).
Run:  ml\\.venv\\Scripts\\python ml/scripts/synth_tr_plates.py --config ml/configs/ocr.yaml
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import fail, imwrite_jpg, load_config, resolve  # noqa: E402

__version__ = "1.2.0"

PLATE_W, PLATE_H = 240, 150          # mm (Madde 33(1)(b)(1), Ek-5 drawings)
LINE_Y = ((15, 65), (85, 135))       # mm from the top: 5 border + 10, 50 high, 20 gap
DIGIT_W, LETTER_W, GAP = 28, 35, 8   # mm


# ---------- pure helpers (unit tested) ----------

def random_text(rng: random.Random, fmt: str, letters: str, provinces: list[int]) -> tuple[str, str, str]:
    """fmt "<letters>L<digits>D", e.g. "2L3D" -> (line1, line2, full text)."""
    nl, nd = int(fmt[0]), int(fmt[2])
    line1 = f"{rng.choice(provinces):02d}" + "".join(rng.choice(letters) for _ in range(nl))
    first = rng.choice("123456789")  # a digit group does not start with 0
    line2 = first + "".join(rng.choice("0123456789") for _ in range(nd - 1))
    return line1, line2, line1 + line2


def char_boxes(fmt: str, layout: dict) -> list[tuple[str, float, float, float, float]]:
    """(kind, x0, y0, x1, y1) in mm for every character; kind 'D' or 'L'.

    layout[fmt] = {top_left, top_gap, bottom_left}: left margin of the top line (after the 5 mm
    border), gap between the province code and the letters, left margin of the bottom line.
    """
    nl, nd = int(fmt[0]), int(fmt[2])
    lay = layout[fmt]
    out = []
    x = 5 + lay["top_left"]
    for i in range(2):  # province code
        out.append(("D", x, LINE_Y[0][0], x + DIGIT_W, LINE_Y[0][1]))
        x += DIGIT_W + (GAP if i == 0 else 0)
    x += lay["top_gap"]
    for i in range(nl):
        out.append(("L", x, LINE_Y[0][0], x + LETTER_W, LINE_Y[0][1]))
        x += LETTER_W + GAP
    x = 5 + lay["bottom_left"]
    for i in range(nd):
        out.append(("D", x, LINE_Y[1][0], x + DIGIT_W, LINE_Y[1][1]))
        x += DIGIT_W + GAP
    return out


def check_layout(layout: dict) -> None:
    """Every format must fit the 230 mm inside the border exactly (as in the drawings)."""
    for fmt, lay in layout.items():
        nl, nd = int(fmt[0]), int(fmt[2])
        top = lay["top_left"] + 2 * DIGIT_W + GAP + lay["top_gap"] + nl * LETTER_W + (nl - 1) * GAP
        bottom = lay["bottom_left"] + nd * DIGIT_W + (nd - 1) * GAP
        if top > PLATE_W - 10 or bottom > PLATE_W - 10:
            raise ValueError(f"layout {fmt} does not fit: top {top} mm, bottom {bottom} mm")


# ---------- rendering ----------

def render_plate(line1: str, line2: str, fmt: str, sc: dict, rng: random.Random):
    """White plate with black characters at sc['px_per_mm'] (BGR uint8)."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    s = float(sc["px_per_mm"])
    W, H = int(PLATE_W * s), int(PLATE_H * s)
    shade = rng.randint(225, 255)
    img = Image.new("RGB", (W, H), (shade, shade, shade))
    d = ImageDraw.Draw(img)
    bw = max(1, int(round(sc["border_line_mm"] * s)))
    inset = int(round(sc["border_inset_mm"] * s))
    d.rounded_rectangle([inset, inset, W - 1 - inset, H - 1 - inset], radius=int(10 * s), outline=(0, 0, 0), width=bw)
    font_path = resolve(sc["font"]) if not Path(sc["font"]).is_absolute() else Path(sc["font"])
    if not font_path.is_file():
        fail(f"font not found: {font_path}")
    for (kind, x0, y0, x1, y1), ch in zip(char_boxes(fmt, sc["layout"]), line1 + line2):
        box_w, box_h = int((x1 - x0) * s), int((y1 - y0) * s)
        f = ImageFont.truetype(str(font_path), size=box_h * 2)
        l, t, r, b = f.getbbox(ch)
        glyph = Image.new("L", (r - l + 4, b - t + 4), 0)
        ImageDraw.Draw(glyph).text((2 - l, 2 - t), ch, fill=255, font=f)
        natural = glyph.width * box_h / glyph.height
        gw = box_w if natural >= 0.6 * box_w else int(natural)   # narrow glyphs (I, 1) keep their proportion
        glyph = glyph.resize((max(1, gw), box_h), Image.LANCZOS)
        ox = int(x0 * s) + (box_w - gw) // 2
        img.paste((0, 0, 0), (ox, int(y0 * s)), glyph)
    if rng.random() < float(sc["qr_prob"]):  # 15x15 mm code between province code and letters (Madde 35(3))
        x_qr = (5 + sc["layout"][fmt]["top_left"] + 2 * DIGIT_W + GAP) + (sc["layout"][fmt]["top_gap"] - 15) / 2
        if sc["layout"][fmt]["top_gap"] >= 19:
            cells = np.array([[rng.random() < 0.5 for _ in range(21)] for _ in range(21)], np.uint8)
            qr = cv2.resize((1 - cells) * 255, (int(15 * s), int(15 * s)), interpolation=cv2.INTER_NEAREST)
            img.paste(Image.fromarray(qr).convert("RGB"), (int(x_qr * s), int(32.5 * s)))
    if rng.random() < float(sc["tr_band_prob"]):
        d.rectangle([inset, inset, inset + int(40 * s), H - 1 - inset], fill=(0, 51, 153))  # blue (RGB)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def to_crop(plate, ac: dict, rng: random.Random, out_w: int):
    """Perspective/rotation onto a random background, crop around the plate like a detector box."""
    import cv2
    h, w = plate.shape[:2]
    j = float(ac["perspective"])
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + np.float32([[rng.uniform(-j, j) * w, rng.uniform(-j, j) * h] for _ in range(4)])
    ang = np.radians(rng.uniform(-ac["rotate_deg"], ac["rotate_deg"]))
    c = dst.mean(0)
    rot = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]], np.float32)
    dst = (dst - c) @ rot.T + c
    pad = int(0.6 * w)
    dst += pad
    canvas_w, canvas_h = w + 2 * pad, h + 2 * pad
    small = (rng.randint(30, 200) + np.random.default_rng(rng.randrange(1 << 30)).normal(0, 25, (canvas_h // 16 + 1, canvas_w // 16 + 1, 3)))
    bg = cv2.resize(small.clip(0, 255).astype(np.uint8), (canvas_w, canvas_h), interpolation=cv2.INTER_CUBIC)  # smooth noise
    m = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(plate, m, (canvas_w, canvas_h), flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), m, (canvas_w, canvas_h))
    img = np.where(mask[..., None] > 0, warped, bg)
    x0, y0 = dst.min(0)
    x1, y1 = dst.max(0)
    px = rng.uniform(*ac["crop_pad"]) * (x1 - x0)
    py = rng.uniform(*ac["crop_pad"]) * (y1 - y0)
    crop = img[int(max(0, y0 - py)):int(y1 + py), int(max(0, x0 - px)):int(x1 + px)]
    ch, cw = crop.shape[:2]
    return cv2.resize(crop, (out_w, max(1, round(ch * out_w / cw))), interpolation=cv2.INTER_AREA)


def draw_conditions(ac: dict, rng: random.Random) -> dict:
    """Scene conditions shared by all frames of one track (light, blur, glare, dirt)."""
    return {"contrast": rng.uniform(*ac["contrast"]), "brightness": rng.uniform(*ac["brightness"]),
            "glare": (rng.uniform(0, 1), rng.uniform(0, 1), rng.uniform(0.2, 0.6)) if rng.random() < ac["glare_prob"] else None,
            "dirt": [(rng.uniform(0, 1), rng.uniform(0, 1), rng.uniform(0.01, 0.05), rng.uniform(40, 110))
                     for _ in range(rng.randint(1, 4))] if rng.random() < ac["dirt_prob"] else [],
            "blur": rng.uniform(*ac["blur_sigma"])}


def damage(img, ac: dict, rng: random.Random, cond: dict | None = None):
    import cv2
    cond = cond or draw_conditions(ac, rng)
    nrng = np.random.default_rng(rng.randrange(1 << 30))
    out = img.astype(np.float32)
    out = out * cond["contrast"] + cond["brightness"]
    h, w = out.shape[:2]
    if cond["glare"]:
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy, r = cond["glare"][0] * w, cond["glare"][1] * h, cond["glare"][2] * w
        out += 120 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))[..., None]
    for fx, fy, fr, shade in cond["dirt"]:
        cv2.circle(out, (int(fx * w), int(fy * h)), max(1, int(fr * w)), (shade,) * 3, -1)
    out = out + nrng.normal(0, rng.uniform(*ac["noise_sigma"]), out.shape)
    out = out.clip(0, 255).astype(np.uint8)
    sig = cond["blur"] * rng.uniform(0.85, 1.15)
    if sig > 0.05:
        out = cv2.GaussianBlur(out, (0, 0), sig)
    if "motion_blur_prob" in ac:  # hard profile only: keeps the default profile's random stream unchanged
        out = hard_damage(out, ac, rng)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(*ac["jpeg_quality"])])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def motion_kernel(length: int, angle_deg: float) -> np.ndarray:
    """Normalised line kernel for linear motion blur."""
    import cv2
    k = np.zeros((length, length), np.float32)
    k[length // 2, :] = 1.0
    m = cv2.getRotationMatrix2D(((length - 1) / 2, (length - 1) / 2), angle_deg, 1.0)
    k = cv2.warpAffine(k, m, (length, length))
    return k / max(k.sum(), 1e-6)


def hard_damage(img, ac: dict, rng: random.Random):
    """Harder capture effects: uneven light, gamma, motion blur, low-resolution capture."""
    import cv2
    out = img.astype(np.float32)
    h, w = out.shape[:2]
    if rng.random() < ac["shadow_prob"]:  # linear light gradient across the plate
        a = np.radians(rng.uniform(0, 360))
        g = (np.mgrid[0:h, 0:w][1] * np.cos(a) + np.mgrid[0:h, 0:w][0] * np.sin(a))
        g = (g - g.min()) / max(np.ptp(g), 1e-6)
        out *= (rng.uniform(ac["shadow_min"], 0.9) + (1 - ac["shadow_min"]) * g)[..., None]
    gamma = rng.uniform(*ac["gamma"])
    out = 255.0 * (out.clip(0, 255) / 255.0) ** gamma
    out = out.clip(0, 255).astype(np.uint8)
    if rng.random() < ac["motion_blur_prob"]:
        n = max(2, int(round(rng.uniform(*ac["motion_blur_len"]) * w)))
        ang = rng.uniform(-30, 30) if rng.random() < 0.8 else rng.uniform(60, 120)
        out = cv2.filter2D(out, -1, motion_kernel(n, ang))
    if rng.random() < ac["lowres_prob"]:  # captured smaller than shown, then scaled back up
        f = rng.uniform(*ac["lowres_factor"])
        small = cv2.resize(out, (max(8, int(w / f)), max(4, int(h / f))), interpolation=cv2.INTER_AREA)
        out = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    return out


def make_tracks(sc: dict, out: Path) -> None:
    """Multi-frame tracks for the consensus simulation: each plate text at several width levels, `frames`
    crops per track with widths in [(1 - jitter) * level, level]; scene conditions shared per track."""
    tc = sc["tracks"]
    if (out / "tracks_index.csv").exists():
        fail(f"{out / 'tracks_index.csv'} exists; remove it to regenerate")
    rng = random.Random(f"synth-tr-tracks-{tc['seed']}")
    rows = []
    for p in range(int(tc["n_plates"])):
        fmt = rng.choice(sorted(sc["layout"]))
        l1, l2, text = random_text(rng, fmt, sc["letters"], list(range(1, 82)))
        plate = render_plate(l1, l2, fmt, sc, rng)
        for level in tc["widths"]:
            cond = draw_conditions(sc["augment"], rng)
            track = f"p{p:04d}_w{level}"
            for fr in range(int(tc["frames"])):
                w = int(round(level * rng.uniform(1 - float(tc["width_jitter"]), 1.0)))
                img = damage(to_crop(plate, sc["augment"], rng, w), sc["augment"], rng, cond)
                sid = f"{track}_f{fr}"
                imwrite_jpg(out / "tracks" / f"{sid}.jpg", img, 95)
                rows.append({"id": sid, "split": "tracks", "text": text, "line1": l1, "line2": l2, "format": fmt,
                             "width": img.shape[1], "height": img.shape[0], "track": track, "track_width": level})
    with (out / "tracks_index.csv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print(f"{len(rows)} track crops -> {out / 'tracks'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True, help="ml/configs/ocr.yaml (synth block)")
    ap.add_argument("--tracks", action="store_true", help="only the multi-frame tracks (synth.tracks)")
    ap.add_argument("--profile", default="default", choices=["default", "hard"],
                    help="hard: synth.augment updated with synth.augment_hard, written to <out>_hard")
    ap.add_argument("--splits", nargs="+", default=None, help="only these splits (default: all of synth.splits)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    sc = cfg["synth"]
    check_layout(sc["layout"])
    out = resolve(cfg["out_root"]) / sc["out"]
    if args.profile == "hard":
        sc["augment"] = {**sc["augment"], **sc["augment_hard"]}
        sc["splits"] = {**sc["splits"], **sc.get("splits_hard", {})}
        sc["augment_split"] = sc.get("augment_hard_split", {})
        out = out.with_name(out.name + "_hard")
    if args.splits:
        sc["splits"] = {k: v for k, v in sc["splits"].items() if k in args.splits}
    if args.tracks:
        make_tracks(sc, out)
        return
    if (out / "index.csv").exists():
        fail(f"{out / 'index.csv'} exists; remove the folder to regenerate")
    letters = sc["letters"]
    provinces = list(range(1, 82))
    rows = []
    for split, sp in sc["splits"].items():
        rng = random.Random(f"synth-tr-{split}-{sp['seed']}")
        for i in range(int(sp["n"])):
            fmt = rng.choice(sorted(sc["layout"]))
            l1, l2, text = random_text(rng, fmt, letters, provinces)
            plate = render_plate(l1, l2, fmt, sc, rng)
            ac = {**sc["augment"], **(sc.get("augment_split", {}).get(split) or {})}
            w = rng.randint(*ac["width_px"])
            img = damage(to_crop(plate, ac, rng, w), ac, rng)
            sid = f"{split}_{i:05d}"
            imwrite_jpg(out / split / f"{sid}.jpg", img, 95)
            rows.append({"id": sid, "split": split, "text": text, "line1": l1, "line2": l2, "format": fmt,
                         "width": img.shape[1], "height": img.shape[0]})
    with (out / "index.csv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    (out / "index.json").write_text(json.dumps({"script_version": __version__, "synth": sc, "n": len(rows)}, indent=1),
                                    encoding="utf-8")
    print(f"{len(rows)} plates -> {out}")


if __name__ == "__main__":
    main()
