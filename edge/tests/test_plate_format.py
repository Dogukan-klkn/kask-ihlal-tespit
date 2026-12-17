import pytest

from app.ocr.plate_format import PLATE_LETTERS, best_correction, candidates, correct_lines, is_valid, normalize, text_of


def chars(text, conf=0.9):
    return [(c, conf) for c in text]


@pytest.mark.parametrize("text", ["34A1234", "34A12345", "34AB123", "34AB1234", "34ABC12", "34ABC123",
                                  "01ABC12", "81ABC12", "06AB123"])
def test_valid_formats(text):
    assert is_valid(text)


@pytest.mark.parametrize("text", ["00ABC12", "82ABC12", "34ABCD12", "34ABC1", "34A123", "3ABC12",
                                  "34ÇAB12", "34abc12", "34AB12345", "",
                                  "34Q1234", "34AW123", "34XYZ12"])  # Q, W, X are not plate letters
def test_invalid_formats(text):
    assert not is_valid(text)


def test_normalize_cleans_and_keeps_confidences():
    out = normalize([("3", 0.9), ("4", 0.8), (" ", 0.5), ("a", 0.7), ("-", 0.4), ("İ", 0.6), ("ş", 0.5)])
    assert out == [("3", 0.9), ("4", 0.8), ("A", 0.7), ("I", 0.6), ("S", 0.5)]
    assert text_of(out) == "34AIS"


@pytest.mark.parametrize("raw,expected", [
    ("34ABC12", "34ABC12"),   # already valid, nothing to change
    ("34A8C12", "34ABC12"),   # 8 in the letter zone -> B
    ("34ABCI2", "34ABC12"),   # I in the digit zone -> 1
    ("3OABC12", "30ABC12"),   # O in the province code -> 0
    ("S4ABC12", "54ABC12"),   # S in the province code -> 5
    ("34AB0Z3", "34AB023"),   # Z in the digit zone -> 2 (2-letter layout keeps 0 as a digit)
    ("O6GA12", None),         # 6 characters: no Turkish layout has this length
])
def test_position_based_correction(raw, expected):
    cand = best_correction(chars(raw))
    assert (cand.text if cand else None) == expected


def test_correction_keeps_original_confidence_of_corrected_char():
    cand = best_correction([("3", 0.9), ("4", 0.9), ("A", 0.9), ("8", 0.4), ("C", 0.9), ("1", 0.9), ("2", 0.9)])
    assert cand.text == "34ABC12"
    assert cand.chars[3] == ("B", 0.4) and cand.corrections == 1


def test_ambiguous_boundary_prefers_untouched_high_confidence_characters():
    # "34AB812": 2 letters + 3 digits needs no change; 1 letter + 4 digits would turn B into 8
    # and 3 letters + 2 digits would turn 8 into B.
    cands = {c.text for c in candidates(chars("34AB812"))}
    assert cands == {"34AB812", "34A8812", "34ABB12"}
    assert best_correction(chars("34AB812")).text == "34AB812"
    # Score = confidence of untouched characters: 6 x 0.9 + 0.1 beats 6 x 0.9 even for a weak "8".
    weak8 = chars("34AB") + [("8", 0.1)] + chars("12")
    assert best_correction(weak8).text == "34AB812"


def test_unmappable_character_in_wrong_zone_gives_no_candidate():
    assert best_correction(chars("34ABCX2")) is None  # X cannot be a digit
    assert best_correction(chars("34A7C12")) is None  # 7 has no letter look-alike


# ---------------------------------------------------------------- official letter set (decision 76)

def test_plate_letters_are_the_official_set():
    assert PLATE_LETTERS == "ABCDEFGHIJKLMNOPRSTUVYZ"
    assert all(is_valid(f"34{c}1234") for c in PLATE_LETTERS)


def test_q_in_digit_zone_becomes_zero():
    assert best_correction(chars("34AB1Q3")).text == "34AB103"


def test_w_or_x_in_letter_zone_is_invalid():
    assert best_correction(chars("34AW123")) is None
    assert best_correction(chars("34XB123")) is None


def test_q_in_letter_zone_becomes_o():
    assert best_correction(chars("34QBC12")).text == "34OBC12"


def test_q_between_letters_and_digits_is_ambiguous_without_line_information():
    """34ABQ12: Q -> 0 (2 letters + 3 digits) or Q -> O (3 letters + 2 digits); one correction
    each, so the 7.5 tie rule decides. Line-by-line reading resolves it (test_consensus)."""
    assert {c.text for c in candidates(chars("34ABQ12"))} == {"34AB012", "34ABO12", "34A8012"}
    best = best_correction(chars("34ABQ12"))
    assert best.corrections == 1 and best.text == "34AB012"   # equal score: alphabetical tie-break


# ---------------------------------------------------------------- zones from the line split (decision 72)

def test_correct_lines_upper_letters_lower_digits():
    c = correct_lines(chars("34A8"), chars("12O4"))
    assert c.text == "34AB1204" and c.corrections == 2


def test_correct_lines_province_digits_are_corrected():
    assert correct_lines(chars("3LAB"), chars("123")).text == "31AB123"


def test_correct_lines_rejects_layouts_the_regex_rejects():
    assert correct_lines(chars("34ABCD"), chars("12")) is None     # 4 letters
    assert correct_lines(chars("34ABC"), chars("1234")) is None    # 3 letters + 4 digits
    assert correct_lines(chars("34A"), chars("123")) is None       # 1 letter + 3 digits
    assert correct_lines(chars("34"), chars("1234")) is None       # no letters
    assert correct_lines(chars("34AB"), []) is None
    assert correct_lines(chars("34AB"), chars("12K4")) is None     # K has no digit look-alike
