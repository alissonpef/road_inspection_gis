"""RF-DETR ONNX detector adapter (Apache-2.0)."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.model_card import ModelCard

from .base import DetectorAdapter, RawDet, clip_box, collect_canonical_detections


def _sigmoid(x: NDArray[np.float32]) -> NDArray[np.float32]:
    arr = 1.0 / (1.0 + np.exp(-np.clip(x, -60.0, 60.0)))
    return np.asarray(arr, dtype=np.float32)


class RfDetrAdapter(DetectorAdapter):
    """Decodes RF-DETR ONNX outputs (`dets` [1,Q,4] cxcywh norm + `labels` [1,Q,C] logits)."""

    def postprocess(
        self,
        outputs: dict[str, NDArray[np.float32]],
        card: ModelCard,
        *,
        score_threshold: float,
    ) -> list[RawDet]:
        """Decode native RF-DETR or canonical ONNX output tensors."""
        if "boxes" in outputs and "scores" in outputs and "labels" in outputs:
            return collect_canonical_detections(outputs, card, score_threshold=score_threshold)

        dets = outputs.get("dets")
        if dets is None:
            dets = outputs.get("pred_boxes")
        logits = outputs.get("labels")
        if logits is None:
            logits = outputs.get("pred_logits")
        if dets is None or logits is None:
            raise KeyError(f"Unexpected RF-DETR ONNX outputs: {sorted(outputs)}")

        boxes_cxcywh = dets[0]
        probs = _sigmoid(logits[0])
        n_classes = len(card.classes)
        if probs.shape[-1] > n_classes:
            probs = probs[:, :n_classes]

        cls_indices = np.argmax(probs, axis=-1)
        scores = probs[np.arange(len(probs)), cls_indices]

        results: list[RawDet] = []
        for idx in range(len(scores)):
            sc = float(scores[idx])
            if sc < score_threshold:
                continue
            cx, cy, w, h = boxes_cxcywh[idx]
            clipped = clip_box(cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)
            if clipped is not None:
                results.append(RawDet(int(cls_indices[idx]), sc, *clipped))
        return results
