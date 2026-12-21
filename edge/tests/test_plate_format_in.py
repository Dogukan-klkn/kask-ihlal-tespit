"""Indian plate rules (decision 96); the Turkish rules are covered by test_plate_format.py."""
import numpy as np
import pytest
from pydantic import ValidationError

from app.config import OcrConfig
from app.evidence.annotate import format_plate
from app.ocr.consensus import READ, UNREADABLE, LineText, OcrBox, consensus, read_crop, read_lines
from app.ocr.plate_format import TR, best_correction, correct_lines, is_valid
from app.ocr.plate_formats import plate_format
from app.ocr.worker import PaddlePlateReader

IN = plate_format("IN")


def lines(upper, lower, conf=0.99):
    return read_lines(LineText(upper, conf), LineText(lower, conf), IN)


@pytest.mark.parametrize("text", ["TS17C3932", "TS35D1579", "TS15EG8120", "AP13N0386", "OD02A0001"])
def test_valid(text):
    assert is_valid(text, IN) and not is_valid(text)  # and never a Turkish plate


@pytest.mark.parametrize("text", [
    "34ABC12", "XX17C3932", "TS00C3932", "TS17I3932", "TS17O3932", "TS17C393", "TS17C39321", "TS173932",
    "TS17ABCD3932", "KA01ABC1234", "TS15FTH2422", "TS 17 C 3932", "ts17c3932", ""])
def test_invalid(text):
    assert not is_valid(text, IN)


@pytest.mark.parametrize("upper, lower, text", [
    ("TS17", "C3932", "TS17C3932"),       # series on the lower line
    ("TS07G", "Z0195", "TS07GZ0195"),     # series on both lines
    ("TS08EA", "1234", "TS08EA1234"),     # series on the upper line
    ("TSIS", "EG8120", "TS15EG8120"),     # I -> 1, S -> 5 in the district
    ("T517", "C3932", "TS17C3932"),       # 5 -> S in the state
    ("0D02", "A0001", "OD02A0001"),       # 0 -> O in the state
    ("TS17", "C39S2", "TS17C3952"),       # S -> 5 in the number
    ("TS15", "E68120", "TS15EG8120"),     # 6 -> G in the series
    ("TS 17", "C-3932", "TS17C3932"),     # separators are dropped
])
def test_line_correction(upper, lower, text):
    assert lines(upper, lower).text == text


@pytest.mark.parametrize("upper, lower", [
    ("TS35", "01579"),      # 0 in the series: O is not a series letter, never guessed as D
    ("TS17", "IC3932"),     # the IND strip read as I
    ("TS1", "7C3932"),      # upper line without state + district
    ("TS17C3", "932"),      # lower line shorter than the number
    ("LIS1", "GEW2627"),    # unknown state
    ("TS17", "K39K2"),      # K has no digit look-alike
    ("TS15FT", "H2422"),    # extra letter: three series letters are not read (decision 98)
    ("TS17", ""), ("", ""), ("34ABC", "123")])
def test_uncorrectable_lines_give_no_text(upper, lower):
    r = lines(upper, lower)
    assert r.chars is None and r.raw == upper + lower


def test_joint_mode_uses_the_same_rules():
    chars = [(c, 0.9) for c in "TSISEG8120"]
    assert best_correction(chars, IN).text == "TS15EG8120" and best_correction(chars) is None
    boxes = [OcrBox("TS17", 0.9, (0, 0, 9, 9)), OcrBox("C3932", 0.9, (0, 10, 9, 19))]
    assert read_crop(boxes, 0.7, IN).text == "TS17C3932"


def test_consensus_checks_the_camera_format():
    reads = [lines("TS17", "C3932")] * 3
    res = consensus(reads, True, 0.7, 0.95, 2, IN)
    assert (res.status, res.text) == (READ, "TS17C3932")
    assert consensus(reads, True, 0.7, 0.95, 2).status == UNREADABLE     # Turkish camera
    weak = [lines("TS17", "C3932", 0.9)] * 3
    assert consensus(weak, True, 0.7, 0.95, 2, IN).status == UNREADABLE  # same thresholds as TR


def test_turkish_stays_the_default():
    up, low = [(c, 0.9) for c in "34AB"], [(c, 0.9) for c in "123"]
    assert correct_lines(up, low) == correct_lines(up, low, TR)
    assert correct_lines(up, low, IN) is None
    assert OcrConfig.model_fields["plate_format"].default == "TR"


def test_unknown_format_is_a_config_error(cfg):
    with pytest.raises(ValidationError):
        OcrConfig.model_validate({**cfg.ocr.model_dump(), "plate_format": "DE"})


@pytest.mark.parametrize("code, upper, lower, text", [
    ("IN", "TS17", "C3932", "TS17C3932"), ("TR", "34AB", "123", "34AB123"), ("TR", "TS17", "C3932", None)])
def test_reader_uses_the_configured_format(cfg, tmp_path, code, upper, lower, text):
    class Rec:
        def predict(self, imgs, batch_size):
            return [{"rec_text": t, "rec_score": 0.99} for t in (upper, lower)]
    ocr = cfg.ocr.model_copy(update={"plate_format": code})
    reader = PaddlePlateReader(ocr, tmp_path, factory=lambda c, d: (Rec(), None))
    assert reader.read(np.full((60, 90, 3), 128, np.uint8)).text == text


def test_display_groups():
    assert format_plate("TS17C3932") == "TS 17 C 3932" and format_plate("TS15EG8120") == "TS 15 EG 8120"


def seen_by_ocr(ocr, tmp_path, crop):
    seen = []

    class Rec:
        def predict(self, imgs, batch_size):
            seen.extend(imgs)
            return [{"rec_text": "", "rec_score": 0.0}] * 2
    PaddlePlateReader(ocr, tmp_path, factory=lambda c, d: (Rec(), None)).read(crop)
    return seen


def test_country_strip_is_cut_from_the_upper_line_of_indian_plates_only(cfg, tmp_path):
    crop = np.random.default_rng(0).integers(0, 255, (300, 400, 3), np.uint8)
    assert cfg.ocr.country_strip == {"TR": 0.0, "IN": 0.14}
    full = seen_by_ocr(cfg.ocr.model_copy(update={"country_strip": {}}), tmp_path, crop)
    tr = seen_by_ocr(cfg.ocr, tmp_path, crop)
    assert all(np.array_equal(a, b) for a, b in zip(tr, full))          # Turkish input is unchanged
    up, low = seen_by_ocr(cfg.ocr.model_copy(update={"plate_format": "IN"}), tmp_path, crop)
    assert up.shape[1] == 400 - 56 and np.array_equal(low, full[1])     # lower line keeps its first letter


def test_country_strip_is_validated(cfg):
    for bad in ({"IN": 0.5}, {"IN": -0.1}, {"DE": 0.1}):
        with pytest.raises(ValidationError):
            OcrConfig.model_validate({**cfg.ocr.model_dump(), "country_strip": bad})
