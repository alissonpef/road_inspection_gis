"""Base detector adapter contract and shared postprocessing helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.model_card import ModelCard

PIXEL_BOX_THRESHOLD = 1.5


@dataclass(frozen=True)
class RawDet:
    """Normalized detector output prior to class mapping and road filtering."""

    cls_idx: int
    score: float
    x1: float
    y1: float
    x2: float
    y2: float


class DetectorAdapter(ABC):
    """Interface implemented by all detector ONNX model family adapters."""

    def preprocess(
        self,
        bgr_image: NDArray[np.uint8],
        card: ModelCard,
    ) -> NDArray[np.float32]:
        """Convert BGR uint8 image to normalized NCHW float32 tensor."""
        rgb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
        target_h, target_w = card.input_size
        resized = cv2.resize(rgb, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
        arr = resized.astype(np.float32) / 255.0
        mean = np.array(card.normalize_mean, dtype=np.float32).reshape((1, 1, 3))
        std = np.array(card.normalize_std, dtype=np.float32).reshape((1, 1, 3))
        arr = (arr - mean) / std
        chw = np.transpose(arr, (2, 0, 1))
        return np.expand_dims(chw, axis=0).astype(np.float32)

    @abstractmethod
    def postprocess(
        self,
        outputs: dict[str, NDArray[np.float32]],
        card: ModelCard,
        *,
        score_threshold: float,
    ) -> list[RawDet]:
        """Convert ONNX output tensors into filtered normalized `RawDet` objects."""


def clip_box(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float, float, float] | None:
    """Clip normalized box to [0, 1] and discard degenerate boxes."""
    cx1 = max(0.0, min(1.0, float(x1)))
    cy1 = max(0.0, min(1.0, float(y1)))
    cx2 = max(0.0, min(1.0, float(x2)))
    cy2 = max(0.0, min(1.0, float(y2)))
    if cx2 <= cx1 or cy2 <= cy1:
        return None
    return (cx1, cy1, cx2, cy2)


def collect_canonical_detections(
    outputs: dict[str, NDArray[np.float32]],
    card: ModelCard,
    *,
    score_threshold: float,
    normalize_pixels: bool = False,
) -> list[RawDet]:
    """Decode canonical `(boxes, scores, labels)` ONNX outputs into filtered `RawDet` objects."""
    boxes = outputs["boxes"][0]
    scores = outputs["scores"][0]
    labels = outputs["labels"][0]
    h, w = card.input_size
    is_pixel = normalize_pixels and bool(
        boxes.size > 0 and float(np.max(boxes)) > PIXEL_BOX_THRESHOLD
    )
    n_classes = len(card.classes)
    results: list[RawDet] = []
    for box, score, label in zip(boxes, scores, labels, strict=False):
        sc = float(score)
        cls_idx = int(label)
        if sc < score_threshold or not (0 <= cls_idx < n_classes):
            continue
        coords = (box[0] / w, box[1] / h, box[2] / w, box[3] / h) if is_pixel else box[:4]
        clipped = clip_box(coords[0], coords[1], coords[2], coords[3])
        if clipped is not None:
            results.append(RawDet(cls_idx, sc, *clipped))
    return results
