import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from compare_ap_by_video import paired_bootstrap, per_video_matches  # noqa: E402


def image(video, pcls, pconf, gcls):
    box = np.array([[0, 0, .1, .1]] * len(gcls), float).reshape(-1, 4)
    return {"video": video, "gcls": np.array(gcls), "gbox": box, "pcls": np.array(pcls),
            "pconf": np.array(pconf, float), "pbox": box[:len(pcls)]}


def test_identical_models_have_zero_difference():
    ims = [image("a", [0], [.9], [0]), image("b", [0], [.8], [0, 0])]
    m = per_video_matches(ims, [0])
    assert m["a"][0][2] == 1 and m["b"][0][2] == 2
    r = paired_bootstrap(m, m, [0], 50, 0)
    assert r["mean"]["diff"] == 0 and r["mean"]["diff_ci95"] == [0, 0]


def test_better_model_has_positive_difference():
    worse = per_video_matches([image("a", [], [], [0]), image("b", [0], [.8], [0])], [0])
    better = per_video_matches([image("a", [0], [.9], [0]), image("b", [0], [.8], [0])], [0])
    r = paired_bootstrap(worse, better, [0], 200, 0)
    assert r[0]["b"] > r[0]["a"] and r["mean"]["diff"] > 0
