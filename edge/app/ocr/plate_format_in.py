"""Indian plate rules (decision 96), used by cameras with `ocr.plate_format: IN`.

Standard series: state code (2 letters), district code (2 digits), series (1-2 letters, never I or
O because they look like 1 and 0), number (4 digits), e.g. TS 17 C 3932. On two-line plates the
number is always the end of the lower line; the series letters may stand on either line
(TS17 / C3932 or TS07G / Z0195). Not covered: BH series, one-digit Delhi districts, short numbers
and three-letter series: a mark read as an extra letter gave a valid but wrong plate (TS15FTH2422 for
TS15FH2422), so those plates stay UNREADABLE and the reviewer types them (decision 98).
"""
from __future__ import annotations

import re

from .plate_format import TO_DIGIT, PlateFormat

STATES = ("AN AP AR AS BR CG CH DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ NL OD OR PB PY "
          "RJ SK TG TN TR TS UA UK UP WB").split()
PLATE_RE_IN = re.compile(rf"^({'|'.join(STATES)})(0[1-9]|[1-9][0-9])([A-HJ-NP-Z]{{1,2}})([0-9]{{4}})$")

HEAD = "LLDD"      # state + district
NUMBER_LEN = 4
SERIES = (1, 2)

# 0 -> O and 1 -> I only help in the state code: the regex rejects both letters in the series.
TO_LETTER_IN = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}


def _zones(length: int) -> list[str]:
    n = length - len(HEAD) - NUMBER_LEN
    return [HEAD + "L" * n + "D" * NUMBER_LEN] if n in SERIES else []


def _line_zones(upper: int, lower: int) -> str | None:
    """The upper line holds at least state + district, the lower line at least the number."""
    if upper < len(HEAD) or lower < NUMBER_LEN:
        return None
    found = _zones(upper + lower)
    return found[0] if found else None


IN = PlateFormat("IN", PLATE_RE_IN, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", TO_LETTER_IN, TO_DIGIT, _zones, _line_zones)
