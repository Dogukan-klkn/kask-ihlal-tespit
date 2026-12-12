import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluate"))
from detection_metrics import (average_precision, best_f1, box_iou, bucket_names, confusion,  # noqa: E402
                               match, pr_curve, size_bucket)


def test_box_iou_basic_and_empty():
    a = np.array([[0, 0, 10, 10]])
    b = np.array([[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30]])
    assert box_iou(a, b) == pytest.approx(np.array([[1.0, 50 / 150, 0.0]]))
    assert box_iou(np.zeros((0, 4)), b).shape == (0, 3)


def test_match_is_greedy_by_confidence_and_one_to_one():
    gt = np.array([[0, 0, 10, 10]])
    preds = np.array([[0, 0, 10, 10], [0, 0, 10, 9]])
    tp, g2p = match(preds, [0.3, 0.9], gt)
    # the higher-confidence prediction takes the GT even though its IoU is lower
    assert tp.tolist() == [False, True] and g2p.tolist() == [1]


def test_match_respects_iou_threshold():
    tp, g2p = match(np.array([[0, 0, 10, 10]]), [0.9], np.array([[5, 0, 15, 10]]), iou_thr=0.5)
    assert not tp.any() and g2p.tolist() == [-1]


def test_average_precision_perfect_and_half():
    # Same quirk as Ultralytics: the envelope drops to 0 exactly at recall 1, so a perfect ranking gives 0.995.
    assert average_precision(np.array([0.9, 0.8]), np.array([True, True]), 2) == pytest.approx(0.995)
    # one of two GT found: precision 1 up to recall 0.5 and 0 beyond the highest recall reached
    assert average_precision(np.array([0.9]), np.array([True]), 2) == pytest.approx(0.5, abs=0.01)
    assert np.isnan(average_precision(np.array([]), np.array([], dtype=bool), 0))


def test_pr_curve_and_best_f1():
    conf = np.array([0.9, 0.8, 0.3, 0.2])
    tp = np.array([True, True, False, True])
    c = pr_curve(conf, tp, 4, np.array([0.1, 0.5, 0.95]))
    assert c["precision"].tolist() == pytest.approx([0.75, 1.0, 1.0])
    assert c["recall"].tolist() == pytest.approx([0.75, 0.5, 0.0])
    b = best_f1(c)
    assert b["threshold"] == pytest.approx(0.1) and b["f1"] == pytest.approx(0.75)


def test_size_buckets():
    assert [size_bucket(x) for x in (3, 16, 31.9, 32, 64, 200)] == ["<16", "16-32", "16-32", "32-64", ">=64", ">=64"]
    assert bucket_names() == ["<16", "16-32", "32-64", ">=64"]


def test_confusion_matrix_counts_swaps_misses_and_false_positives():
    gt_box = np.array([[0, 0, 10, 10], [20, 0, 30, 10], [40, 0, 50, 10]])
    gt_cls = np.array([3, 4, 5])
    pred_box = np.array([[0, 0, 10, 10], [20, 0, 30, 10], [60, 0, 70, 10]])
    pred_cls = np.array([4, 4, 3])  # helmet predicted as no_helmet, correct, false positive
    m = confusion(pred_cls, pred_box, gt_cls, gt_box, nc=6)
    assert m[4, 3] == 1 and m[4, 4] == 1  # [pred][true]
    assert m[3, 6] == 1  # false positive -> background column
    assert m[6, 5] == 1  # missed plate -> background row
    assert m.sum() == 4
