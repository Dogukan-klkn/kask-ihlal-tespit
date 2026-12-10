import pytest

from app.ocr.consensus import (NO_PLATE, READ, UNREADABLE, OcrBox, PlateRead, consensus,
                               merge_lines, read_crop)
from app.ocr.plate_format import text_of

CONS_MIN, CHAR_MIN = 0.70, 0.50  # values of edge/config/cam01.yaml


def read(text, conf):
    return read_crop([OcrBox(text, conf, (0, 0, 100, 20))])


def test_two_line_plate_is_merged_top_to_bottom_left_to_right():
    boxes = [OcrBox("12", 0.9, (60, 30, 90, 50)),    # bottom line, right part
             OcrBox("34", 0.9, (10, 0, 40, 20)),     # top line, left
             OcrBox("ABC", 0.9, (45, 2, 90, 22)),    # top line, right (slightly lower)
             ]
    assert text_of(merge_lines(boxes)) == "34ABC12"
    # Motorcycle plate layout: "34 AB" on top, "123" below; given bottom-first.
    boxes = [OcrBox("123", 0.8, (10, 40, 80, 70)), OcrBox("34 AB", 0.9, (5, 0, 85, 30))]
    assert read_crop(boxes).text == "34AB123"


def test_character_confidences_are_used_when_available():
    box = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.3, 0.9, 0.9, 0.9))
    assert merge_lines([box])[3] == ("B", 0.3)
    # A length mismatch falls back to the box confidence.
    box = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.5,))
    assert all(c == 0.9 for _, c in merge_lines([box]))


def test_proje_7_6_example():
    """34ABC12 (0.91) / 34ARC12 (0.62) / 34ABC12 (0.88) -> 34ABC12, consensus ~0.963, READ."""
    reads = [read("34ABC12", 0.91), read("34ARC12", 0.62), read("34ABC12", 0.88)]
    res = consensus(reads, plate_seen=True, consensus_conf_min=CONS_MIN, char_conf_min=CHAR_MIN)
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
    res = consensus(reads, True, CONS_MIN, CHAR_MIN)
    assert res.text == "34ABC12"
    assert res.consensus_conf == pytest.approx((6 + 2 / 3) / 7)


def test_single_low_confidence_read_is_unreadable():
    """Decision 44: agreement alone (1.00 for one read) is not enough for READ."""
    res = consensus([read("34ABC12", 0.30)], True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None
    assert res.consensus_conf == 1.0 and res.min_char_conf == pytest.approx(0.30)


def test_single_clear_read_is_read():
    res = consensus([read("34ABC12", 0.95)], True, CONS_MIN, CHAR_MIN)
    assert res.status == READ and res.text == "34ABC12"


def test_every_winning_character_must_reach_char_conf_min():
    # Two agreeing reads, strong everywhere except one character read weakly by both.
    weak = (0.9, 0.9, 0.9, 0.4, 0.9, 0.9, 0.9)
    reads = [read_crop([OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=weak)])] * 2
    res = consensus(reads, True, CONS_MIN, CHAR_MIN)
    assert res.consensus_conf == 1.0 and res.min_char_conf == pytest.approx(0.4)
    assert res.status == UNREADABLE


def test_low_agreement_is_unreadable():
    reads = [read("34ABC12", 0.9), read("34ARC12", 0.9), read("34AKC12", 0.9), read("34AHC12", 0.9)]
    res = consensus(reads, True, CONS_MIN, CHAR_MIN)
    assert res.consensus_conf == pytest.approx((6 + 0.25) / 7)  # 0.893 >= 0.70, still READ
    assert res.status == READ
    res = consensus(reads, True, consensus_conf_min=0.95, char_conf_min=CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None


def test_most_supported_length_wins_and_invalid_reads_do_not_vote():
    reads = [read("34AB123", 0.6), read("34AB123", 0.6), read("34AB1234", 0.99), read("XX", 0.99)]
    res = consensus(reads, True, CONS_MIN, CHAR_MIN)
    assert res.text == "34AB123"
    assert [r["text"] for r in res.reads] == ["34AB123", "34AB123", "34AB1234", "XX"]


def test_equal_support_length_tie_goes_to_higher_confidence():
    reads = [read("34AB123", 0.6), read("34AB1234", 0.9)]
    assert consensus(reads, True, CONS_MIN, CHAR_MIN).text == "34AB1234"


def test_vote_result_failing_regex_is_unreadable():
    # Same length, different layouts: position-wise winners mix them into "34A1C34",
    # which is not a Turkish plate, so nothing is reported.
    a = OcrBox("34A1234", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.9, 0.3, 0.9, 0.9))
    b = OcrBox("34ABC12", 0.9, (0, 0, 1, 1), char_confs=(0.9, 0.9, 0.9, 0.3, 0.9, 0.3, 0.3))
    reads = [read_crop([a]), read_crop([b])]
    res = consensus(reads, True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.text is None


def test_no_plate_box_seen_gives_no_plate():
    res = consensus([], plate_seen=False, consensus_conf_min=CONS_MIN, char_conf_min=CHAR_MIN)
    assert res.status == NO_PLATE and res.text is None and res.consensus_conf is None


def test_plate_seen_but_nothing_valid_is_unreadable():
    res = consensus([read("???", 0.9), PlateRead(raw="", chars=None)], True, CONS_MIN, CHAR_MIN)
    assert res.status == UNREADABLE and res.consensus_conf is None
    assert res.to_manifest()["consensus_conf"] is None
