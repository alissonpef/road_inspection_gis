"""Unit tests for image quality assessment and MVP ROI privacy crop."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from asfalto.privacy.anonymizer import apply_roi_crop
from asfalto.quality.blur import assess_quality


def test_blur_score_sharp_vs_blurred(fixtures_dir: Path) -> None:
    """Sharp synthetic road fixture passes quality; Gaussian-blurred fixture is flagged blurry."""
    sharp = cv2.imread(str(fixtures_dir / "images" / "synthetic_pothole_01.jpg"))
    blurred = cv2.imread(str(fixtures_dir / "images" / "synthetic_blur_01.jpg"))
    assert sharp is not None and blurred is not None

    q_sharp = assess_quality(sharp)
    q_blur = assess_quality(blurred)

    assert q_sharp.is_usable is True
    assert q_sharp.reasons == []
    assert q_blur.is_usable is False
    assert "blurry" in q_blur.reasons
    assert q_sharp.blur_laplacian_var > q_blur.blur_laplacian_var * 10


def test_quality_reasons_too_dark() -> None:
    """Underexposed dark image must be flagged with reason 'too_dark'."""
    dark = np.full((384, 640, 3), 12, dtype=np.uint8)
    # Add sharp small grid so blur doesn't hide brightness behavior
    dark[::8, ::8] = 28
    report = assess_quality(dark)
    assert report.is_usable is False
    assert "too_dark" in report.reasons
    assert report.brightness_mean < 40.0


def test_quality_reasons_too_bright_and_saturated() -> None:
    """Overexposed saturated image triggers 'too_bright' and 'saturated'."""
    bright = np.full((384, 640, 3), 252, dtype=np.uint8)
    report = assess_quality(bright)
    assert report.is_usable is False
    assert "too_bright" in report.reasons
    assert "saturated" in report.reasons


def test_privacy_roi_crop(fixtures_dir: Path) -> None:
    """ROI crop retains only the lower road half, stripping upper sky/pedestrian region (RNF-09)."""
    img = cv2.imread(str(fixtures_dir / "images" / "synthetic_pothole_01.jpg"))
    assert img is not None
    h, w = img.shape[:2]
    cropped = apply_roi_crop(img, top_ratio=0.5)
    assert cropped.shape == (h - h // 2, w, 3)
    assert np.array_equal(cropped, img[h // 2 :, :])
