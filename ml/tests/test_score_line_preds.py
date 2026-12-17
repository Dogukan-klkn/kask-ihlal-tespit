import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from score_line_preds import plate_reads, summarise  # noqa: E402


def _rows(kind, pid, width, layout, truth, lines):
    return [{"path": f"{pid}_{width}_{i}", "set": kind, "plate_id": pid, "group": truth, "layout": layout,
             "width": width, "src_width": "150", "line": str(i), "truth_line": t, "truth": truth}
            for i, t in enumerate(lines)]


def test_plate_reads_and_summary():
    lines = (_rows("rodosol", "a", "orig", "Brazilian", "MRH7545", ["MRH", "7545"])
             + _rows("rodosol", "a", "90", "Brazilian", "MRH7545", ["MRH", "7545"])
             + _rows("synth", "s", "orig", "2L3D", "34AB123", ["34AB", "123"]))
    preds = {"a_orig_0": {"text": "MRH", "score": 0.99}, "a_orig_1": {"text": "7S45", "score": 0.9},
             "a_90_0": {"text": "MRN", "score": 0.8}, "a_90_1": {"text": "7545", "score": 0.9},
             "s_orig_0": {"text": "34A8", "score": 0.95}, "s_orig_1": {"text": "12O", "score": 0.95}}
    reads = {(r["id"], str(r["width"])): r for r in plate_reads(lines, preds)}
    a = reads[("a", "orig")]
    assert a["raw"] == "MRH7S45" and a["format_fixed"] == "MRH7545" and a["corrected"] == "MRH7545"
    assert reads[("a", "90")]["corrected"] == "MRN7545"  # valid but wrong plate
    assert reads[("s", "orig")]["corrected"] == "34AB120"  # zones from the line split; wrong last digit
    s = summarise(list(reads.values()))
    assert s["rodosol|all"]["n"] == 2 and s["rodosol|all"]["format_exact"] == 0.5
    assert s["rodosol|all"]["wrong_among_read"] == 0.5
    assert s["synth|orig"]["read_rate"] == 1.0 and s["synth|orig"]["read_correct"] == 0.0
