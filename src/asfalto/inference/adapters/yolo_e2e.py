"""End-to-end NMS-free and raw-anchor YOLO ONNX adapter (used only if ALLOW_AGPL=true)."""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.model_card import ModelCard

from .base import PIXEL_BOX_THRESHOLD, DetectorAdapter, RawDet, clip_box

_ANCHOR_COORDS = 4
_E2E_COLS = 6
_RAW_NDIM = 2
_NMS_IOU_THRESHOLD = 0.45


def _decode_raw_yolo_anchors(
    tensor: NDArray[np.float32],
    card: ModelCard,
    score_threshold: float,
) -> list[RawDet]:
    h, w = card.input_size
    preds = tensor.T
    scores_mat = preds[:, _ANCHOR_COORDS:]
    cls_ids = np.argmax(scores_mat, axis=1)
    confs = scores_mat[np.arange(len(preds)), cls_ids]
    keep_mask = confs >= score_threshold
    if not np.any(keep_mask):
        return []

    preds, cls_ids, confs = preds[keep_mask], cls_ids[keep_mask], confs[keep_mask]
    is_pixel = bool(float(np.max(preds[:, :_ANCHOR_COORDS])) > PIXEL_BOX_THRESHOLD)
    x_scale, y_scale = (w, h) if is_pixel else (1.0, 1.0)
    cx, cy = preds[:, 0] / x_scale, preds[:, 1] / y_scale
    bw, bh = preds[:, 2] / x_scale, preds[:, 3] / y_scale
    x1s, y1s = cx - bw / 2.0, cy - bh / 2.0

    boxes_xywh = [
        [float(x1 * w), float(y1 * h), float(bwi * w), float(bhi * h)]
        for x1, y1, bwi, bhi in zip(x1s, y1s, bw, bh, strict=False)
    ]
    indices = cv2.dnn.NMSBoxes(
        boxes_xywh,
        [float(c) for c in confs],
        score_threshold,
        _NMS_IOU_THRESHOLD,
    )
    results: list[RawDet] = []
    for raw_idx in np.array(indices).reshape(-1):
        i = int(raw_idx)
        clipped = clip_box(
            float(x1s[i]),
            float(y1s[i]),
            float(x1s[i] + bw[i]),
            float(y1s[i] + bh[i]),
        )
        if clipped is not None:
            results.append(RawDet(int(cls_ids[i]), float(confs[i]), *clipped))
    return results


class YoloE2EAdapter(DetectorAdapter):
    """Decodes YOLO ONNX output `[1, N, 6]` (NMS-free) or `[1, 4+C, A]` (raw anchors + NMS)."""

    def postprocess(
        self,
        outputs: dict[str, NDArray[np.float32]],
        card: ModelCard,
        *,
        score_threshold: float,
    ) -> list[RawDet]:
        """Decode YOLO ONNX outputs into filtered normalized `RawDet` detections."""
        tensor = next(iter(outputs.values()))[0]
        if (
            tensor.ndim == _RAW_NDIM
            and tensor.shape[0] == _ANCHOR_COORDS + len(card.classes)
            and tensor.shape[1] > _E2E_COLS
        ):
            return _decode_raw_yolo_anchors(tensor, card, score_threshold)

        h, w = card.input_size
        is_pixel = bool(
            tensor.size > 0 and float(np.max(tensor[:, :_ANCHOR_COORDS])) > PIXEL_BOX_THRESHOLD
        )
        results: list[RawDet] = []
        for row in tensor:
            sc = float(row[4])
            cls_idx = round(float(row[5]))
            if sc < score_threshold or not (0 <= cls_idx < len(card.classes)):
                continue
            coords = (
                (row[0] / w, row[1] / h, row[2] / w, row[3] / h)
                if is_pixel
                else row[:_ANCHOR_COORDS]
            )
            clipped = clip_box(coords[0], coords[1], coords[2], coords[3])
            if clipped is not None:
                results.append(RawDet(cls_idx, sc, *clipped))
        return results
