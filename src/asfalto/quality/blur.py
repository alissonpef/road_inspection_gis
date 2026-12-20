"""Image quality metrics: Laplacian blur variance, brightness, saturation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import yaml
from numpy.typing import NDArray

from asfalto.schemas.primitives import QualityReport

DEFAULT_QUALITY_CONFIG = Path("configs/quality.yaml")
_GRAY_NDIM = 2


@dataclass(frozen=True)
class QualityConfig:
    """Thresholds controlling whether an input frame is usable for inference."""

    target_width: int = 1024
    blur_min: float = 60.0
    brightness_min: float = 40.0
    brightness_max: float = 220.0
    saturated_pixel_threshold: int = 250
    saturated_max: float = 0.25


def load_quality_config(path: Path | str = DEFAULT_QUALITY_CONFIG) -> QualityConfig:
    """Load quality thresholds from YAML."""
    config_path = Path(path)
    if not config_path.exists():
        return QualityConfig()
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    return QualityConfig(
        target_width=int(data.get("target_width", 1024)),
        blur_min=float(data.get("blur_min", 60.0)),
        brightness_min=float(data.get("brightness_min", 40.0)),
        brightness_max=float(data.get("brightness_max", 220.0)),
        saturated_pixel_threshold=int(data.get("saturated_pixel_threshold", 250)),
        saturated_max=float(data.get("saturated_max", 0.25)),
    )


def assess_quality(
    bgr_image: NDArray[np.uint8],
    config: QualityConfig | None = None,
) -> QualityReport:
    """Evaluate blur (Laplacian variance), brightness mean, and saturation ratio on a BGR image."""
    cfg = config or load_quality_config()
    gray = (
        bgr_image if bgr_image.ndim == _GRAY_NDIM else cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    )

    h, w = gray.shape[:2]
    if w != cfg.target_width and w > 0:
        scale = cfg.target_width / float(w)
        new_h = max(1, round(h * scale))
        resized = cv2.resize(gray, (cfg.target_width, new_h), interpolation=cv2.INTER_AREA)
    else:
        resized = gray

    lap = cv2.Laplacian(resized, cv2.CV_64F)
    blur_var = float(lap.var())
    brightness_mean = float(resized.mean())
    saturated_ratio = float(np.mean(resized >= cfg.saturated_pixel_threshold))

    reasons: list[Literal["blurry", "too_dark", "too_bright", "saturated"]] = []
    if blur_var < cfg.blur_min:
        reasons.append("blurry")
    if brightness_mean < cfg.brightness_min:
        reasons.append("too_dark")
    if brightness_mean > cfg.brightness_max:
        reasons.append("too_bright")
    if saturated_ratio > cfg.saturated_max:
        reasons.append("saturated")

    return QualityReport(
        blur_laplacian_var=round(blur_var, 4),
        brightness_mean=round(brightness_mean, 4),
        saturated_ratio=round(saturated_ratio, 6),
        is_usable=len(reasons) == 0,
        reasons=reasons,
    )
