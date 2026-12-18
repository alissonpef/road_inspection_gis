"""D-FINE ONNX detector adapter (Apache-2.0)."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.model_card import ModelCard

from .base import DetectorAdapter, RawDet, collect_canonical_detections


class DFineAdapter(DetectorAdapter):
    """Decodes D-FINE official ONNX export (`labels`, `boxes`, `scores`)."""

    def postprocess(
        self,
        outputs: dict[str, NDArray[np.float32]],
        card: ModelCard,
        *,
        score_threshold: float,
    ) -> list[RawDet]:
        """Decode D-FINE ONNX outputs, normalizing pixel xyxy boxes when needed."""
        return collect_canonical_detections(
            outputs,
            card,
            score_threshold=score_threshold,
            normalize_pixels=True,
        )
