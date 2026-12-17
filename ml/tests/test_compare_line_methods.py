import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from compare_line_methods import INF, choose_threshold, compare, eff_width, mix  # noqa: E402


def r(width, src, hit):
    return {"width": width, "src_width": src, "hit": hit, "ms": 1.0}


def test_eff_width_and_mix():
    assert eff_width(r("orig", 97, True)) == 97 and eff_width(r(40, 97, True)) == 40
    none = {"a": r(40, 100, False), "b": r(90, 100, True)}
    enh = {"a": r(40, 100, True), "b": r(90, 100, False)}
    assert mix(none, enh, 0) == enh and mix(none, enh, INF) == none
    assert mix(none, enh, 55) == {"a": none["a"], "b": enh["b"]}


def test_choose_threshold_prefers_less_enhancement_on_ties():
    none = {"a": r(40, 100, True), "b": r(90, 100, False)}
    enh = {"a": r(40, 100, False), "b": r(90, 100, True)}
    t, scores = choose_threshold(none, enh, [0, 40, 55, 90, INF])
    assert scores[55] == 1.0 and t == 90  # 55 and 90 both perfect; the larger wins


def test_compare_counts():
    base = {"a": r(40, 1, True), "b": r(40, 1, False), "c": r(40, 1, False)}
    new = {"a": r(40, 1, False), "b": r(40, 1, True), "c": r(40, 1, True)}
    assert compare(base, new) == {"n": 3, "exact_base": 0.3333, "exact": 0.6667, "fixed": 2, "broken": 1}


def test_br_correct():
    from compare_line_methods import br_correct
    assert br_correct("MR1754S", "Brazilian") == "MRI7545"
    assert br_correct("GZZ8B51", "Brazilian") == "GZZ8851"
    assert br_correct("RIO2B18", "Mercosur") == "RIO2B18"
    assert br_correct("R1O2818", "Mercosur") == "RIO2B18"
    assert br_correct("ABC12", "Brazilian") == "ABC12"
    assert br_correct("QRD7252", "Brazilian") == "QRD7252"
