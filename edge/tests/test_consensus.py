import pytest

from app.ocr.consensus import (NO_PLATE, READ, UNREADABLE, LineText, OcrBox, PlateRead, agreement,
                               consensus, merge_lines, read_crop, read_lines, vertical_overlap_ratio)
from app.ocr.plate_format import text_of

# Mechanics of the 7.6 vote are tested with the pre-decision-73 gates (char 0.50, no agreement
# requirement); the shipped decision-73 values are tested in the "READ rule" section below.
CONS_MIN, CHAR_MIN = 0.70, 0.50
OVERLAP = 0.7  # ocr.line_overlap_min (decision 70)


def read(text, conf):
    return read_crop([OcrBox(text, conf, (0, 0, 100, 20))], OVERLAP)


def cons(reads, plate_seen=True, consensus_conf_min=CONS_MIN, char_conf_min=CHAR_MIN, min_agreeing_reads=1):
    return consensus(reads, plate_seen, consensus_conf_min, char_conf_min, min_agreeing_reads)


def test_two_line_plate_is_merged_top_to_bottom_left_to_right():
    boxes = [OcrBox("12", 0.9, (60, 30, 90, 50)),    # bottom line, right part
             OcrBox("34", 0.9, (10, 0, 40, 20)),     # top line, left
             OcrBox("ABC", 0.9, (45, 2, 90, 22)),    # top line, right (slightly lower)
             ]
    assert text_of(merge_lines(boxes, OVERLAP)) == "34ABC12"
    # Motorcycle plate layout: "34 AB" on top, "123" below; given bottom-first.
    boxes = [OcrBox("123", 0.8, (10, 40, 80, 70)), OcrBox("34 AB", 0.9, (5, 0, 85, 30))]
    assert read_crop(boxes, OVERLAP).text == "34AB123"


def test_character_confidences_are_used_when_available():
    box = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.3, 0.9, 0.9, 0.9))
    assert merge_lines([box], OVERLAP)[3] == ("B", 0.3)
    # A length mismatch falls back to the box confidence.
    box = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.5,))
    assert all(c == 0.9 for _, c in merge_lines([box], OVERLAP))


def test_proje_7_6_example():
    """34ABC12 (0.91) / 34ARC12 (0.62) / 34ABC12 (0.88) -> 34ABC12, consensus ~0.963, READ."""
    reads = [read("34ABC12", 0.91), read("34ARC12", 0.62), read("34ABC12", 0.88)]
    res = cons(reads, plate_seen=True, consensus_conf_min=CONS_MIN, char_conf_min=CHAR_MIN)
    assert res.status == READ and res.text == "34ABC12"
    assert res.consensus_conf == pytest.approx((6 + 1.79 / 2.41) / 7, abs=1e-9)
    assert round(res.consensus_conf, 3) == 0.963
    assert res.to_manifest() == {
        "status": "READ", "text": "34ABC12", "consensus_conf": 0.96,
        "reads": [{"text": "34ABC12", "conf": 0.91}, {"text": "34ARC12", "conf": 0.62},
                  {"text": "34ABC12", "conf": 0.88}]}


def test_correction_happens_before_consensus():
    # "34A8C12" is corrected to 34ABC12 first, so it supports B instead of splitting the vote.
    reads = [read("34ABC12", 0.8), read("34A8C12", 0.8), read("34ARC12", 0.8)]
    res = cons(reads, True, CONS_MIN, CHAR_MIN)
    assert res.text == "34ABC12"
    assert res.consensus_conf == pytest.approx((6 + 2 / 3) / 7)


def test_single_low_confidence_read_is_unreadable():
    """Decision 44: agreement alone (1.00 for one read) is not enough for READ."""
    res = cons([read("34ABC12", 0.30)], True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None
    assert res.consensus_conf == 1.0 and res.min_char_conf == pytest.approx(0.30)


def test_single_clear_read_is_read():
    res = cons([read("34ABC12", 0.95)], True, CONS_MIN, CHAR_MIN)
    assert res.status == READ and res.text == "34ABC12"


def test_every_winning_character_must_reach_char_conf_min():
    # Two agreeing reads, strong everywhere except one character read weakly by both.
    weak = (0.9, 0.9, 0.9, 0.4, 0.9, 0.9, 0.9)
    reads = [read_crop([OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=weak)], OVERLAP)] * 2
    res = cons(reads, True, CONS_MIN, CHAR_MIN)
    assert res.consensus_conf == 1.0 and res.min_char_conf == pytest.approx(0.4)
    assert res.status == UNREADABLE


def test_low_agreement_is_unreadable():
    reads = [read("34ABC12", 0.9), read("34ARC12", 0.9), read("34AKC12", 0.9), read("34AHC12", 0.9)]
    res = cons(reads, True, CONS_MIN, CHAR_MIN)
    assert res.consensus_conf == pytest.approx((6 + 0.25) / 7)  # 0.893 >= 0.70, still READ
    assert res.status == READ
    res = cons(reads, True, consensus_conf_min=0.95, char_conf_min=CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None


def test_most_supported_length_wins_and_invalid_reads_do_not_vote():
    reads = [read("34AB123", 0.6), read("34AB123", 0.6), read("34AB1234", 0.99), read("XX", 0.99)]
    res = cons(reads, True, CONS_MIN, CHAR_MIN)
    assert res.text == "34AB123"
    assert [r["text"] for r in res.reads] == ["34AB123", "34AB123", "34AB1234", "XX"]


def test_equal_support_length_tie_goes_to_higher_confidence():
    reads = [read("34AB123", 0.6), read("34AB1234", 0.9)]
    assert cons(reads, True, CONS_MIN, CHAR_MIN).text == "34AB1234"


def test_vote_result_failing_regex_is_unreadable():
    # Same length, different layouts: position-wise winners mix them into "34A1C34",
    # which is not a Turkish plate, so nothing is reported.
    a = OcrBox("34A1234", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.9, 0.3, 0.9, 0.9))
    b = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.3, 0.9, 0.3, 0.3))
    reads = [read_crop([a], OVERLAP), read_crop([b], OVERLAP)]
    res = cons(reads, True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None


def test_no_plate_box_seen_gives_no_plate():
    res = cons([], plate_seen=False, consensus_conf_min=CONS_MIN, char_conf_min=CHAR_MIN)
    assert res.status == NO_PLATE and res.text is None and res.consensus_conf is None


def test_plate_seen_but_nothing_valid_is_unreadable():
    res = cons([read("???", 0.9), PlateRead(raw="", chars=None)], True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.consensus_conf is None
    assert res.to_manifest()["consensus_conf"] is None


# ---------------------------------------------------------------- line merge (decision 70)

def test_skewed_two_line_plate_keeps_its_lines():
    """Old rule: the lower box centre fell inside the tilted upper box -> one line, 6235PYM."""
    upper = OcrBox("PYM", 0.9, (10, 0, 60, 40))
    lower = OcrBox("6235", 0.9, (0, 20, 70, 60))   # overlap 20 / 40 = 0.5 < 0.7
    assert vertical_overlap_ratio(upper, lower) == pytest.approx(0.5)
    assert text_of(merge_lines([lower, upper], OVERLAP)) == "PYM6235"


def test_single_line_split_into_two_boxes_stays_one_line():
    """A one-line plate read as two boxes with a slight vertical shift stays left to right."""
    right = OcrBox("1234", 0.9, (60, 3, 120, 33))
    left = OcrBox("34AB", 0.9, (0, 0, 55, 30))    # overlap 27 / 30 = 0.9 >= 0.7
    assert text_of(merge_lines([right, left], OVERLAP)) == "34AB1234"


def test_single_box_plate_is_unchanged():
    assert text_of(merge_lines([OcrBox("34ABC12", 0.9, (0, 0, 100, 20))], OVERLAP)) == "34ABC12"


def test_overlap_threshold_is_a_parameter():
    upper = OcrBox("PYM", 0.9, (10, 0, 60, 40))
    lower = OcrBox("6235", 0.9, (0, 20, 70, 60))
    assert text_of(merge_lines([lower, upper], 0.5)) == "6235PYM"   # 0.5 >= 0.5: same line


def test_vertical_overlap_ratio_edge_cases():
    a = OcrBox("A", 0.9, (0, 0, 10, 10))
    assert vertical_overlap_ratio(a, OcrBox("B", 0.9, (0, 20, 10, 30))) == 0.0   # disjoint
    assert vertical_overlap_ratio(a, OcrBox("B", 0.9, (0, 5, 10, 5))) == 0.0     # zero height


# ---------------------------------------------------------------- line-by-line reading (decision 72)

def test_read_lines_joins_upper_then_lower_with_zone_correction():
    r = read_lines(LineText("34A8", 0.95), LineText("12O4", 0.9))
    assert r.text == "34AB1204" and r.raw == "34A812O4"
    assert r.chars[0] == ("3", 0.95) and r.chars[-1] == ("4", 0.9)   # line confidence per character


def test_read_lines_letter_left_on_lower_line_is_invalid():
    assert read_lines(LineText("34AB", 0.95), LineText("12K4", 0.95)).chars is None


def test_read_lines_invalid_province_code():
    assert read_lines(LineText("99AB", 0.95), LineText("1234", 0.95)).chars is None
    assert read_lines(LineText("00AB", 0.95), LineText("1234", 0.95)).chars is None


def test_read_lines_q_in_letter_zone_becomes_o():
    """Unambiguous with line information (decision 76): upper 34ABQ -> 34ABO."""
    assert read_lines(LineText("34ABQ", 0.95), LineText("12", 0.95)).text == "34ABO12"


def test_read_lines_normalises_spaces_and_turkish_letters():
    assert read_lines(LineText("34 ÇB", 0.95), LineText(" 123", 0.95)).text == "34CB123"


def test_read_lines_empty_lines():
    assert read_lines(LineText("34", 0.95), LineText("1234", 0.95)).chars is None   # no letters
    assert read_lines(LineText("34AB", 0.95), LineText("", 0.95)).chars is None


# ---------------------------------------------------------------- READ rule (decision 73)

AGREE, CHAR_73 = 2, 0.90  # edge/config ocr.min_agreeing_reads, ocr.char_conf_min


def cons73(reads):
    return consensus(reads, True, CONS_MIN, CHAR_73, AGREE)


def test_single_confident_read_is_not_read():
    res = cons73([read("34ABC12", 0.99)])
    assert res.status == UNREADABLE and res.text is None


def test_two_identical_reads_are_read():
    res = cons73([read("34ABC12", 0.95), read("34ABC12", 0.95)])
    assert res.status == READ and res.text == "34ABC12"


def test_two_of_three_agree_with_the_consensus():
    reads = [read("34ABC12", 0.95), read("34ABC12", 0.95), read("34ARC12", 0.95)]
    assert agreement(reads, "34ABC12") == 2
    res = cons73(reads)
    assert res.status == READ and res.text == "34ABC12"


def test_two_different_reads_are_not_read():
    res = cons73([read("34ABC12", 0.95), read("34ARC12", 0.96)])
    assert res.status == UNREADABLE


def test_two_identical_reads_below_line_confidence_are_not_read():
    res = cons73([read("34ABC12", 0.85), read("34ABC12", 0.85)])
    assert res.status == UNREADABLE and res.min_char_conf == pytest.approx(0.85)


def test_consensus_pieced_from_disagreeing_reads_is_not_read():
    """Position-wise winners can form a text no single read gave."""
    a = OcrBox("34ABC12", 0.95, (0, 0, 1, 1), char_confs=(0.95,) * 3 + (0.97,) + (0.95,) * 3)
    b = OcrBox("34ARC13", 0.95, (0, 0, 1, 1), char_confs=(0.95,) * 6 + (0.97,))
    reads = [read_crop([a], OVERLAP), read_crop([b], OVERLAP)]
    assert agreement(reads, "34ABC13") == 0
    assert cons73(reads + reads).status == UNREADABLE
