"""Detection evaluation: mAP@50, mAP@50-95, per-class AP@50, and F1@0.5."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

_IOU_FIFTY = 0.50


@dataclass(frozen=True)
class DetectionSample:
    """Ground-truth and predicted boxes for a single image (xyxy in pixels or normalized)."""

    gt_boxes: NDArray[np.float32]
    gt_labels: NDArray[np.int64]
    pred_boxes: NDArray[np.float32]
    pred_scores: NDArray[np.float32]
    pred_labels: NDArray[np.int64]


def _box_iou_matrix(
    a: NDArray[np.float32],
    b: NDArray[np.float32],
) -> NDArray[np.float32]:
    if a.size == 0 or b.size == 0:
        return np.zeros((len(a), len(b)), dtype=np.float32)
    lt = np.maximum(a[:, None, :2], b[None, :, :2])
    rb = np.minimum(a[:, None, 2:], b[None, :, 2:])
    wh = np.maximum(0.0, rb - lt)
    inter = wh[:, :, 0] * wh[:, :, 1]
    area_a = np.maximum(0.0, a[:, 2] - a[:, 0]) * np.maximum(0.0, a[:, 3] - a[:, 1])
    area_b = np.maximum(0.0, b[:, 2] - b[:, 0]) * np.maximum(0.0, b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    out: NDArray[np.float32] = np.where(union > 0, inter / union, 0.0).astype(np.float32)
    return out


def _collect_class_preds_and_gts(
    samples: list[DetectionSample],
    class_id: int,
) -> tuple[
    list[tuple[int, float, NDArray[np.float32]]],
    dict[int, tuple[NDArray[np.float32], NDArray[np.bool_]]],
    int,
]:
    preds: list[tuple[int, float, NDArray[np.float32]]] = []
    gt_by_img: dict[int, tuple[NDArray[np.float32], NDArray[np.bool_]]] = {}
    total_gt = 0
    for img_idx, sample in enumerate(samples):
        gt_boxes = sample.gt_boxes[sample.gt_labels == class_id]
        gt_by_img[img_idx] = (gt_boxes, np.zeros(len(gt_boxes), dtype=bool))
        total_gt += len(gt_boxes)
        p_mask = sample.pred_labels == class_id
        for box, score in zip(sample.pred_boxes[p_mask], sample.pred_scores[p_mask], strict=False):
            preds.append((img_idx, float(score), box))
    return preds, gt_by_img, total_gt


def _match_predictions(
    preds: list[tuple[int, float, NDArray[np.float32]]],
    gt_by_img: dict[int, tuple[NDArray[np.float32], NDArray[np.bool_]]],
    iou_thresh: float,
) -> tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]:
    preds.sort(key=lambda x: x[1], reverse=True)
    scores = np.array([p[1] for p in preds], dtype=np.float32)
    tp = np.zeros(len(preds), dtype=np.float32)
    fp = np.zeros(len(preds), dtype=np.float32)

    for idx, (img_idx, _score, pbox) in enumerate(preds):
        gt_boxes, matched = gt_by_img[img_idx]
        if len(gt_boxes) == 0:
            fp[idx] = 1.0
            continue
        ious = _box_iou_matrix(pbox[None, :], gt_boxes)[0]
        best_j = int(np.argmax(ious))
        if ious[best_j] >= iou_thresh and not matched[best_j]:
            tp[idx] = 1.0
            matched[best_j] = True
        else:
            fp[idx] = 1.0
    return scores, tp, fp


def _ap_for_class(
    samples: list[DetectionSample],
    class_id: int,
    iou_thresh: float,
) -> tuple[float, NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]:
    """Compute VOC/COCO 101-point interpolated AP plus `(scores, tp, fp)` arrays."""
    preds, gt_by_img, total_gt = _collect_class_preds_and_gts(samples, class_id)
    if total_gt == 0 or not preds:
        empty = np.array([], dtype=np.float32)
        return 0.0, empty, empty, empty

    scores, tp, fp = _match_predictions(preds, gt_by_img, iou_thresh)
    cum_tp, cum_fp = np.cumsum(tp), np.cumsum(fp)
    recalls = cum_tp / float(total_gt)
    precisions = cum_tp / np.maximum(cum_tp + cum_fp, 1e-9)

    recall_grid = np.linspace(0.0, 1.0, 101)
    interp = np.array(
        [
            float(np.max(precisions[recalls >= r])) if np.any(recalls >= r) else 0.0
            for r in recall_grid
        ]
    )
    return float(np.mean(interp)), scores, tp, fp


def _sweep_best_macro_f1(
    class_tp_fp: dict[int, tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]],
    gt_counts: dict[int, int],
) -> tuple[float, float]:
    best_f1 = 0.0
    best_thresh = 0.35
    for thresh in np.linspace(0.10, 0.90, 17):
        f1s: list[float] = []
        for cls_id, (scores, tp, fp) in class_tp_fp.items():
            gt_cnt = gt_counts[cls_id]
            if gt_cnt == 0:
                continue
            keep = scores >= thresh
            tp_sum = float(np.sum(tp[keep])) if scores.size else 0.0
            fp_sum = float(np.sum(fp[keep])) if scores.size else 0.0
            prec = tp_sum / (tp_sum + fp_sum) if (tp_sum + fp_sum) > 0 else 0.0
            rec = tp_sum / float(gt_cnt)
            f1s.append((2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0)
        macro_f1 = float(np.mean(f1s)) if f1s else 0.0
        if macro_f1 > best_f1:
            best_f1 = macro_f1
            best_thresh = float(thresh)
    return best_f1, best_thresh


def evaluate_detections(
    samples: list[DetectionSample],
    class_names: list[str],
    *,
    prefix: str = "val",
) -> dict[str, float]:
    """Compute COCO-style mAP@50, mAP@50-95, per-class AP@50, and optimal-threshold F1@0.5."""
    iou_thresholds = [round(_IOU_FIFTY + 0.05 * i, 2) for i in range(10)]
    metrics: dict[str, float] = {}
    ap50_per_class: list[float] = []
    ap50_95_per_class: list[float] = []
    gt_counts: dict[int, int] = {}
    class_tp_fp: dict[
        int, tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]
    ] = {}

    for cls_id, cls_name in enumerate(class_names):
        gt_cnt = sum(int(np.sum(s.gt_labels == cls_id)) for s in samples)
        gt_counts[cls_id] = gt_cnt
        if gt_cnt == 0:
            metrics[f"{prefix}_ap50_{cls_name}"] = 0.0
            continue
        aps: list[float] = []
        for iou_t in iou_thresholds:
            ap, scores, tp, fp = _ap_for_class(samples, cls_id, iou_t)
            aps.append(ap)
            if iou_t == _IOU_FIFTY:
                class_tp_fp[cls_id] = (scores, tp, fp)
        ap50_per_class.append(aps[0])
        ap50_95_per_class.append(float(np.mean(aps)))
        metrics[f"{prefix}_ap50_{cls_name}"] = round(aps[0], 4)

    metrics[f"{prefix}_map50"] = round(float(np.mean(ap50_per_class)) if ap50_per_class else 0.0, 4)
    metrics[f"{prefix}_map50_95"] = round(
        float(np.mean(ap50_95_per_class)) if ap50_95_per_class else 0.0, 4
    )
    best_f1, best_thresh = _sweep_best_macro_f1(class_tp_fp, gt_counts)
    metrics[f"{prefix}_f1@0.5"] = round(best_f1, 4)
    metrics[f"{prefix}_best_score_threshold"] = round(best_thresh, 3)
    return metrics
