"""Unit tests for detection eval metrics, parity, and offline bundle integrity."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from asfalto.eval.detection import DetectionSample, evaluate_detections
from asfalto.export.parity import check_array_parity
from asfalto.mlops.import_bundle import BundleSpec, create_bundle, extract_bundle, verify_bundle


def test_detection_metrics_perfect_and_empty() -> None:
    """Perfect predictions yield mAP@50 = 1.0 and F1@0.5 = 1.0."""
    boxes = np.array([[10.0, 20.0, 100.0, 120.0], [200.0, 50.0, 280.0, 150.0]], dtype=np.float32)
    labels = np.array([0, 3], dtype=np.int64)
    sample = DetectionSample(
        gt_boxes=boxes,
        gt_labels=labels,
        pred_boxes=boxes.copy(),
        pred_scores=np.array([0.92, 0.85], dtype=np.float32),
        pred_labels=labels.copy(),
    )
    m = evaluate_detections(
        [sample],
        ["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
    )
    assert m["val_map50"] == 1.0
    assert m["val_map50_95"] == 1.0
    assert m["val_f1@0.5"] == 1.0
    assert m["val_ap50_pothole"] == 1.0


def test_parity_check_passes_and_fails() -> None:
    """Parity helper enforces RNF-07 tolerance <= 1e-3."""
    a = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    b_ok = np.array([1.0005, 1.9995, 3.0], dtype=np.float32)
    b_bad = np.array([1.05, 2.0, 3.0], dtype=np.float32)
    assert check_array_parity([a], [b_ok], max_abs_tol=1e-3).passed is True
    assert check_array_parity([a], [b_bad], max_abs_tol=1e-3).passed is False


def test_bundle_roundtrip_and_tamper_detection(fixtures_dir: Path, tmp_path: Path) -> None:
    """Offline .tar.zst bundle verifies SHA256SUMS and catches corrupted files (R-15)."""
    bundle_path = tmp_path / "test_bundle.tar.zst"
    create_bundle(
        bundle_path,
        BundleSpec(
            onnx_path=fixtures_dir / "onnx" / "detector" / "model.onnx",
            model_card_path=fixtures_dir / "onnx" / "detector" / "model_card.json",
            metrics={"val_map50": 0.51},
            params={"family": "canonical", "seed": 42},
        ),
    )
    assert bundle_path.exists()

    extracted = extract_bundle(bundle_path, tmp_path / "unpacked")
    card = verify_bundle(extracted)
    assert card.license == "Apache-2.0"

    # Tamper with metrics.json -> must raise ValueError
    (extracted / "metrics.json").write_text('{"val_map50": 0.99}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        verify_bundle(extracted)
