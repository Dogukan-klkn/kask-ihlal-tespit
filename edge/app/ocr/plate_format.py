"""Turkish plate normalisation, validation and position-based correction (PROJE.md 7.4-7.5).

A reading is a sequence of (character, confidence) pairs so that corrections keep each
character's OCR confidence for the multi-frame consensus (7.6).

Letters are the official Turkish set without Q, W and X (decision 76). With line-by-line
reading (decision 72) the zones are known from the line split: province code and letters on
the upper line, digits on the lower line, so no length guessing is needed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

Chars = list[tuple[str, float]]

# Official plate letters (regulation annex character sheet): no Q, W, X.
PLATE_LETTERS = "ABCDEFGHIJKLMNOPRSTUVYZ"
_L = "[A-PR-VYZ]"
PLATE_RE = re.compile(rf"^(0[1-9]|[1-7][0-9]|80|81)({_L}\d{{4,5}}|{_L}{{2}}\d{{3,4}}|{_L}{{3}}\d{{2,3}})$")

# Letter count -> allowed digit counts after the letters (7.5 table).
LAYOUTS: dict[int, tuple[int, ...]] = {1: (4, 5), 2: (3, 4), 3: (2, 3)}
PROVINCE_LEN = 2

TO_DIGIT = {"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"}
TO_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B",
             "Q": "O"}  # Q is not a plate letter; W and X have no look-alike and stay invalid

# Turkish letters are not used on plates; OCR may still emit them for their Latin look-alikes.
_TURKISH = str.maketrans({"Ç": "C", "Ğ": "G", "İ": "I", "Ö": "O", "Ş": "S", "Ü": "U",
                          "ç": "C", "ğ": "G", "ı": "I", "ö": "O", "ş": "S", "ü": "U"})


def normalize(chars: Chars) -> Chars:
    """Upper-case, map Turkish letters, drop everything that is not A-Z or 0-9."""
    out: Chars = []
    for ch, conf in chars:
        for c in ch.translate(_TURKISH).upper():
            if ("A" <= c <= "Z") or ("0" <= c <= "9"):
                out.append((c, conf))
    return out


def text_of(chars: Chars) -> str:
    return "".join(c for c, _ in chars)


def is_valid(text: str) -> bool:
    return PLATE_RE.fullmatch(text) is not None


@dataclass(frozen=True)
class Candidate:
    chars: tuple[tuple[str, float], ...]
    corrections: int
    score: float  # summed confidence of characters that needed no correction

    @property
    def text(self) -> str:
        return "".join(c for c, _ in self.chars)


def _zones(length: int) -> list[str]:
    """Every letter/digit zone layout ('D'/'L' per position) a plate of this length can have."""
    layouts = []
    for n_letters, digit_counts in LAYOUTS.items():
        for n_digits in digit_counts:
            if PROVINCE_LEN + n_letters + n_digits == length:
                layouts.append("D" * PROVINCE_LEN + "L" * n_letters + "D" * n_digits)
    return layouts


def _fit(chars: Chars, zones: str) -> Candidate | None:
    fixed: list[tuple[str, float]] = []
    corrections, score = 0, 0.0
    for (c, conf), zone in zip(chars, zones):
        want_digit = zone == "D"
        if (c.isdigit() if want_digit else c in PLATE_LETTERS):
            fixed.append((c, conf))
            score += conf
            continue
        mapped = (TO_DIGIT if want_digit else TO_LETTER).get(c)
        if mapped is None:
            return None
        fixed.append((mapped, conf))
        corrections += 1
    cand = Candidate(tuple(fixed), corrections, score)
    return cand if is_valid(cand.text) else None


def correct_lines(upper: Chars, lower: Chars) -> Candidate | None:
    """Position correction when the line split is known (decision 72).

    Upper line: 2-digit province code, then letters; lower line: digits only. The joined
    text must still match PLATE_RE (letter/digit counts, province range).
    """
    if len(upper) <= PROVINCE_LEN or not lower:
        return None
    zones = "D" * PROVINCE_LEN + "L" * (len(upper) - PROVINCE_LEN) + "D" * len(lower)
    return _fit(list(upper) + list(lower), zones)


def candidates(chars: Chars) -> list[Candidate]:
    """All regex-valid corrections of a normalised reading (one per possible zone layout)."""
    found: dict[str, Candidate] = {}
    for zones in _zones(len(chars)):
        cand = _fit(chars, zones)
        if cand is not None and (cand.text not in found or cand.score > found[cand.text].score):
            found[cand.text] = cand
    return list(found.values())


def best_correction(chars: Chars) -> Candidate | None:
    """Regex-valid candidate with the highest confidence of untouched characters (7.5).

    Ties go to fewer corrections, then to the alphabetically first text (deterministic).
    """
    cands = candidates(chars)
    if not cands:
        return None
    return min(cands, key=lambda c: (-c.score, c.corrections, c.text))
