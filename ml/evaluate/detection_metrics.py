"""Detection metrics on cached predictions: matching, AP, P/R/F1 vs threshold, confusion matrix.

Pure numpy, no model access. Conventions follow Ultralytics where it matters for comparison:
AP is the area under the 101-point interpolated precision envelope; a prediction is a true
positive when it is matched one-to-one to a ground-truth box of the same class with IoU >= thr,
matching greedily in descending confidence order (each prediction takes its best free GT).
"""
from __future__ import annotations

import numpy as np

SIZE_EDGES = (16, 32, 64)  # original-pixel edges of the head/plate size buckets


def box_iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU matrix [len(a), len(b)] of xyxy boxes."""
    a = np.asarray(a, dtype=np.float64).reshape(-1, 4)
    b = np.asarray(b, dtype=np.float64).reshape(-1, 4)
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)))
    lt = np.maximum(a[:, None, :2], b[None, :, :2])
    rb = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.clip(rb - lt, 0, None).prod(-1)
    area_a = (a[:, 2:] - a[:, :2]).clip(0).prod(-1)
    area_b = (b[:, 2:] - b[:, :2]).clip(0).prod(-1)
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)


def match(pred_box, pred_conf, gt_box, iou_thr: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Same-class matching for one image.

    Returns (tp[len(pred)] bool aligned with the input order, gt_to_pred[len(gt)] int, -1 = missed).
    """
    pred_conf = np.asarray(pred_conf, dtype=np.float64)
    tp = np.zeros(len(pred_conf), dtype=bool)
    gt_to_pred = np.full(len(np.asarray(gt_box).reshape(-1, 4)), -1, dtype=np.int64)
    if not len(pred_conf) or not len(gt_to_pred):
        return tp, gt_to_pred
    ious = box_iou(pred_box, gt_box)
    for p in np.argsort(-pred_conf, kind="stable"):
        cand = np.where((gt_to_pred < 0) & (ious[p] >= iou_thr))[0]
        if len(cand):
            g = cand[np.argmax(ious[p, cand])]
            gt_to_pred[g] = p
            tp[p] = True
    return tp, gt_to_pred


def average_precision(conf: np.ndarray, tp: np.ndarray, n_gt: int) -> float:
    """101-point interpolated AP (Ultralytics / COCO style)."""
    if n_gt == 0:
        return float("nan")
    if not len(conf):
        return 0.0
    order = np.argsort(-np.asarray(conf), kind="stable")
    tpc = np.cumsum(np.asarray(tp)[order])
    fpc = np.cumsum(~np.asarray(tp)[order])
    recall = tpc / n_gt
    precision = tpc / (tpc + fpc)
    # Sentinels as in Ultralytics 8.4.183 compute_ap: precision drops to 0 right after the highest
    # recall reached, so unreachable recall contributes nothing (COCO definition).
    mrec = np.concatenate(([0.0], recall, [recall[-1]], [1.0]))
    mpre = np.concatenate(([1.0], precision, [0.0], [0.0]))
    mpre = np.flip(np.maximum.accumulate(np.flip(mpre)))
    x = np.linspace(0, 1, 101)
    return float(np.trapezoid(np.interp(x, mrec, mpre), x))


def pr_curve(conf: np.ndarray, tp: np.ndarray, n_gt: int, thresholds: np.ndarray) -> dict[str, np.ndarray]:
    """Precision, recall and F1 when only predictions with conf >= t are kept."""
    conf = np.asarray(conf)
    tp = np.asarray(tp, dtype=bool)
    keep = conf[None, :] >= np.asarray(thresholds)[:, None]
    n_tp = (keep & tp[None, :]).sum(1)
    n_pred = keep.sum(1)
    p = np.where(n_pred > 0, n_tp / np.maximum(n_pred, 1), 1.0)
    r = n_tp / n_gt if n_gt else np.zeros(len(thresholds))
    f1 = np.where(p + r > 0, 2 * p * r / np.maximum(p + r, 1e-12), 0.0)
    return {"threshold": np.asarray(thresholds), "precision": p, "recall": r, "f1": f1}


def best_f1(curve: dict[str, np.ndarray]) -> dict[str, float]:
    """Threshold with the highest F1 (ties: the higher threshold)."""
    f1 = curve["f1"]
    i = int(np.flatnonzero(f1 == f1.max())[-1])
    return {k: float(v[i]) for k, v in curve.items()}


def size_bucket(px: float, edges=SIZE_EDGES) -> str:
    if px < edges[0]:
        return f"<{edges[0]}"
    for lo, hi in zip(edges, edges[1:]):
        if px < hi:
            return f"{lo}-{hi}"
    return f">={edges[-1]}"


def bucket_names(edges=SIZE_EDGES) -> list[str]:
    return [f"<{edges[0]}"] + [f"{lo}-{hi}" for lo, hi in zip(edges, edges[1:])] + [f">={edges[-1]}"]


def confusion(pred_cls, pred_box, gt_cls, gt_box, nc: int, iou_thr: float = 0.5) -> np.ndarray:
    """Class-agnostic one-to-one matching by descending IoU -> matrix[pred][true].

    Index nc is background: column nc = predictions without a GT (false positives),
    row nc = GT boxes without a prediction (missed). Apply the confidence filter beforehand.
    """
    m = np.zeros((nc + 1, nc + 1), dtype=np.int64)
    pred_cls = np.asarray(pred_cls, dtype=np.int64)
    gt_cls = np.asarray(gt_cls, dtype=np.int64)
    ious = box_iou(pred_box, gt_box)
    used_p, used_g = set(), set()
    if ious.size:
        pairs = np.argwhere(ious >= iou_thr)
        pairs = pairs[np.argsort(-ious[pairs[:, 0], pairs[:, 1]], kind="stable")]
        for p, g in pairs:
            if p in used_p or g in used_g:
                continue
            used_p.add(p)
            used_g.add(g)
            m[pred_cls[p], gt_cls[g]] += 1
    for p in range(len(pred_cls)):
        if p not in used_p:
            m[pred_cls[p], nc] += 1
    for g in range(len(gt_cls)):
        if g not in used_g:
            m[nc, gt_cls[g]] += 1
    return m
