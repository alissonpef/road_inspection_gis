"""Canonical ONNX detector adapter used by CI fixtures."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.model_card import ModelCard

from .base import DetectorAdapter, RawDet, collect_canonical_detections


class CanonicalAdapter(DetectorAdapter):
    """Expects ONNX outputs: boxes[1,N,4] (norm xyxy), scores[1,N], labels[1,N]."""

    def postprocess(
        self,
        outputs: dict[str, NDArray[np.float32]],
        card: ModelCard,
        *,
        score_threshold: float,
    ) -> list[RawDet]:
        """Decode canonical ONNX detector tensors."""
        return collect_canonical_detections(outputs, card, score_threshold=score_threshold)
