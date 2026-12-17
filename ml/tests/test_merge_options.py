import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from merge_options import OcrBox, is_line_swap, merge_edge, merge_overlap, merge_slope, tally  # noqa: E402


def quad(x1, y1, x2, y2, dy=0.0):
    """Quadrilateral whose right side is shifted by dy (tilted text)."""
    return [[x1, y1], [x2, y1 + dy], [x2, y2 + dy], [x1, y2]]


def tilted_plate():
    # Upper line "PYM" sits to the right and the plate is tilted, so the boxes overlap vertically
    # and the lower line's centre falls inside the upper box's span.
    q1, q2 = quad(30, 10, 100, 40, dy=-12), quad(10, 30, 90, 60, dy=-12)
    b = lambda t, q: OcrBox(t, 1.0, (min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)))  # noqa: E731
    return [b("PYM", q1), b("6235", q2)], [q1, q2]


def test_edge_rule_swaps_tilted_lines_and_slope_fixes_it():
    boxes, polys = tilted_plate()
    assert merge_edge(boxes) == "6235PYM"
    assert merge_slope(boxes, polys) == "PYM6235"


def test_overlap_threshold():
    boxes, _ = tilted_plate()  # boxes y -2..40 and 18..60: overlap 22 / 42 = 0.52
    assert merge_overlap(boxes, 0.6) == "PYM6235"
    assert merge_overlap(boxes, 0.5) == "6235PYM"
    same_line = [OcrBox("AB", 1, (0, 0, 20, 10)), OcrBox("CD", 1, (25, 2, 45, 12))]
    assert merge_overlap(same_line, 0.5) == "ABCD"


def test_line_swap_and_tally():
    assert is_line_swap("6235PYM", "PYM6235") and not is_line_swap("PYM6235", "PYM6235")
    assert not is_line_swap("PYM623", "PYM6235")
    assert tally([True, False, True], [True, True, False]) == {"n": 3, "exact_base": 0.6667, "exact_new": 0.6667, "fixed": 1, "broken": 1}
