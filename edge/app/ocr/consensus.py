"""Line merging (7.4) and character-level multi-frame consensus (7.6) for plate readings.

Order (7.1): every crop's OCR boxes -> line merge -> normalise -> position correction (7.5)
-> consensus over crops -> plate_status. The system never fills in a plate it could not read:
anything short of READ has no text.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .plate_format import Chars, best_correction, is_valid, normalize, text_of

READ, UNREADABLE, NO_PLATE = "READ", "UNREADABLE", "NO_PLATE"


@dataclass(frozen=True)
class OcrBox:
    """One text box returned by the OCR engine for a plate crop."""
    text: str
    conf: float
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 inside the crop
    char_confs: tuple[float, ...] | None = None  # per-character confidences when available

    def chars(self) -> Chars:
        if self.char_confs is not None and len(self.char_confs) == len(self.text):
            return list(zip(self.text, self.char_confs))
        return [(c, self.conf) for c in self.text]


def merge_lines(boxes: list[OcrBox]) -> Chars:
    """Two-line plates: lines top to bottom, boxes left to right within a line (7.4).

    A box joins a line when its vertical centre lies inside the vertical span of a box
    already on that line, so no pixel threshold is needed.
    """
    lines: list[list[OcrBox]] = []
    for b in sorted(boxes, key=lambda b: (b.box[1] + b.box[3]) / 2):
        cy = (b.box[1] + b.box[3]) / 2
        for line in lines:
            if any(o.box[1] <= cy <= o.box[3] for o in line):
                line.append(b)
                break
        else:
            lines.append([b])
    out: Chars = []
    for line in lines:
        for b in sorted(line, key=lambda b: b.box[0]):
            out.extend(b.chars())
    return out


@dataclass(frozen=True)
class PlateRead:
    """One crop's reading. `chars` is the corrected reading, or None if no valid correction exists."""
    raw: str
    chars: tuple[tuple[str, float], ...] | None

    @property
    def text(self) -> str | None:
        return None if self.chars is None else "".join(c for c, _ in self.chars)

    @property
    def conf(self) -> float:
        src = self.chars or ()
        return sum(c for _, c in src) / len(src) if src else 0.0


def read_crop(boxes: list[OcrBox]) -> PlateRead:
    chars = normalize(merge_lines(boxes))
    cand = best_correction(chars)
    return PlateRead(raw=text_of(chars), chars=cand.chars if cand else None)


@dataclass(frozen=True)
class PlateResult:
    status: str
    text: str | None
    consensus_conf: float | None
    min_char_conf: float | None
    reads: list[dict] = field(default_factory=list)

    def to_manifest(self) -> dict:
        return {"status": self.status, "text": self.text,
                "consensus_conf": None if self.consensus_conf is None else round(self.consensus_conf, 2),
                "reads": self.reads}


def consensus(reads: list[PlateRead], plate_seen: bool,
              consensus_conf_min: float, char_conf_min: float) -> PlateResult:
    """Character-level, confidence-weighted vote over the crops of one track (7.6).

    plate_seen: whether any frame of the track had a plate box (NO_PLATE vs UNREADABLE).
    """
    # Manifest "reads" (8.3): corrected text when valid, else the raw normalised reading.
    log = [{"text": r.text if r.text is not None else r.raw, "conf": round(r.conf, 2)} for r in reads]
    if not plate_seen:
        return PlateResult(NO_PLATE, None, None, None, log)
    valid = [r for r in reads if r.chars is not None]
    if not valid:
        return PlateResult(UNREADABLE, None, None, None, log)

    # Step 2: most supported length (number of reads; summed confidence breaks ties).
    by_len: dict[int, list[PlateRead]] = defaultdict(list)
    for r in valid:
        by_len[len(r.chars)].append(r)
    group = max(by_len.values(), key=lambda g: (len(g), sum(r.conf for r in g)))

    # Step 3 + 5 (+ 6): per-position confidence sums, winner, vote ratio and winner confidence.
    text, ratios, winner_confs = [], [], []
    for pos in range(len(group[0].chars)):
        sums: dict[str, float] = defaultdict(float)
        votes: Counter = Counter()
        for r in group:
            c, conf = r.chars[pos]
            sums[c] += conf
            votes[c] += 1
        winner = max(sums, key=lambda c: (sums[c], votes[c], c))
        total = sum(sums.values())
        text.append(winner)
        ratios.append(sums[winner] / total if total > 0 else 0.0)
        winner_confs.append(sums[winner] / votes[winner])
    plate = "".join(text)
    cons = sum(ratios) / len(ratios)
    min_char = min(winner_confs)

    # Step 4: re-validate; then both confidence gates for READ.
    if is_valid(plate) and cons >= consensus_conf_min and min_char >= char_conf_min:
        return PlateResult(READ, plate, cons, min_char, log)
    return PlateResult(UNREADABLE, None, cons, min_char, log)
