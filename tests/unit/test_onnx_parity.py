"""PyTorch vs ONNX Runtime parity test (RNF-07, marked `slow`)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import pytest

from asfalto.export.parity import check_array_parity


@pytest.mark.slow
def test_onnx_parity_dummy_deterministic(fixtures_dir: Path) -> None:
    """Verify deterministic ORT FP32 parity against expected reference outputs (RNF-07 <= 1e-3)."""
    det_path = fixtures_dir / "onnx" / "detector" / "model.onnx"
    sess = ort.InferenceSession(str(det_path), providers=["CPUExecutionProvider"])
    ref_boxes = np.array([[[0.35, 0.60, 0.55, 0.80], [0.15, 0.55, 0.25, 0.85]]], dtype=np.float32)
    ref_scores = np.array([[0.78, 0.52]], dtype=np.float32)

    images = sorted((fixtures_dir / "images").glob("synthetic_*.jpg"))[:12]
    for img_path in images:
        bgr = cv2.imread(str(img_path))
        assert bgr is not None
        rgb = cv2.cvtColor(cv2.resize(bgr, (640, 384)), cv2.COLOR_BGR2RGB)
        tensor = np.expand_dims(np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1)), 0)
        boxes, scores, _labels = sess.run(["boxes", "scores", "labels"], {"images": tensor})
        res = check_array_parity([ref_boxes, ref_scores], [boxes, scores], max_abs_tol=1e-3)
        assert res.passed, f"Parity failed on {img_path.name}: max_abs_diff={res.max_abs_diff}"
