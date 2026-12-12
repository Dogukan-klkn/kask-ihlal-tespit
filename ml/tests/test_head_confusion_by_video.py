import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))

from head_confusion_by_video import bootstrap, matched_heads  # noqa: E402


def image(pcls, pconf, pbox, gcls, gbox):
    return {"pcls": np.array(pcls), "pconf": np.array(pconf), "pbox": np.array(pbox, float).reshape(-1, 4),
            "gcls": np.array(gcls), "gbox": np.array(gbox, float).reshape(-1, 4), "size": (1000, 1000)}


def test_matched_heads_keeps_only_head_pairs_above_conf():
    a, b, c = [0, 0, .02, .02], [.5, .5, .54, .54], [.8, .8, .9, .9]
    im = image([4, 3, 0], [.9, .1, .9], [a, b, c], [3, 3, 0], [a, b, c])
    out = matched_heads(im, 0.25, 3, 4)
    assert [(t, p) for t, p, _ in out] == [(3, 4)]
    assert abs(out[0][2] - 20) < 1e-6


def test_matched_heads_without_predictions():
    assert matched_heads(image([], [], [], [3], [[0, 0, .1, .1]]), 0.25, 3, 4) == []


def test_bootstrap_resamples_whole_videos_and_is_paired():
    wrong, total = np.array([[0, 10], [0, 10]]), np.array([[10, 10], [10, 10]])
    b = bootstrap(wrong, total, 500, 0)
    assert set(np.unique(b)) == {0.0, 0.5, 1.0}
    assert (b[0] == b[1]).all()
