"""Unit tests for ONNX inference pipeline, severity thresholds, and overlay."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from asfalto.inference.overlay import render_overlay
from asfalto.inference.pipeline import LocalPipelineOptions, classify_severity, load_local_pipeline
from asfalto.schemas.primitives import BBox, DefectClass, Severity


def test_severity_thresholds() -> None:
    """Severity tiers strictly follow normalized bbox area thresholds in configs/severity.yaml."""
    small = BBox(x1=0.1, y1=0.1, x2=0.15, y2=0.15)
    med = BBox(x1=0.1, y1=0.1, x2=0.20, y2=0.20)
    large = BBox(x1=0.1, y1=0.1, x2=0.30, y2=0.30)
    assert classify_severity(DefectClass.POTHOLE, small) == Severity.LOW
    assert classify_severity(DefectClass.POTHOLE, med) == Severity.MEDIUM
    assert classify_severity(DefectClass.POTHOLE, large) == Severity.HIGH

    assert classify_severity(DefectClass.CRACK_LONGITUDINAL, small) == Severity.LOW
    assert classify_severity(DefectClass.CRACK_LONGITUDINAL, med) == Severity.MEDIUM
    assert classify_severity(DefectClass.CRACK_LONGITUDINAL, large) == Severity.HIGH

    assert classify_severity(DefectClass.CRACK_ALLIGATOR, med) == Severity.LOW
    assert classify_severity(DefectClass.CRACK_ALLIGATOR, large) == Severity.MEDIUM
    huge = BBox(x1=0.1, y1=0.1, x2=0.5, y2=0.4)
    assert classify_severity(DefectClass.CRACK_ALLIGATOR, huge) == Severity.HIGH


def test_local_pipeline_predict_and_overlay(fixtures_dir: Path, configs_dir: Path) -> None:
    """Canonical dummy ONNX detector run end-to-end and render PNG overlays."""
    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(configs_dir=configs_dir, ort_threads=2, skip_unusable=True),
    )
    sharp = cv2.imread(str(fixtures_dir / "images" / "synthetic_pothole_01.jpg"))
    assert sharp is not None

    resp = pipeline.predict(np.asarray(sharp, dtype=np.uint8))
    assert resp.quality.is_usable is True
    assert len(resp.detections) == 2
    assert resp.timings_ms["total"] > 0

    overlay = render_overlay(np.asarray(sharp, dtype=np.uint8), resp.detections)
    assert overlay.shape == sharp.shape
    assert not np.array_equal(overlay, sharp)

    blurred = cv2.imread(str(fixtures_dir / "images" / "synthetic_blur_01.jpg"))
    assert blurred is not None
    resp_blur = pipeline.predict(np.asarray(blurred, dtype=np.uint8))
    assert resp_blur.quality.is_usable is False
    assert resp_blur.detections == []
