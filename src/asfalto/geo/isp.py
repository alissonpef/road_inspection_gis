"""Proprietary Pavement Health Index (ISP, NOT ASTM D6433 PCI) and 50 m road sections."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from shapely.geometry import LineString
from shapely.ops import substring

from asfalto.geo.utm import from_utm_transformer, to_utm_transformer, transform_geometry

DEFAULT_ISP_CONFIG = Path("configs/isp.yaml")
IspClass = Literal["good", "fair", "poor"]
_MIN_LINESTRING_POINTS = 2


@dataclass(frozen=True)
class IspConfig:
    """Parameters governing ISP calculation per road segment."""

    segment_length_m: float = 50.0
    defect_buffer_m: float = 8.0
    min_score: float = 0.35
    lambda_decay: float = 0.15
    class_weights: dict[str, float] | None = None
    severity_factors: dict[str, float] | None = None
    good_min: float = 80.0
    fair_min: float = 50.0

    def weight_for(self, cls_name: str) -> float:
        """Return configured weight for a defect class."""
        weights = self.class_weights or {
            "crack_longitudinal": 1.0,
            "crack_transverse": 1.0,
            "crack_alligator": 3.0,
            "pothole": 5.0,
            "patch": 2.0,
        }
        return float(weights.get(cls_name, 1.0))

    def severity_factor(self, severity: str) -> float:
        """Return multiplier for a defect severity tier."""
        factors = self.severity_factors or {"low": 1.0, "medium": 1.5, "high": 2.0}
        return float(factors.get(severity, 1.0))


def load_isp_config(path: Path | str = DEFAULT_ISP_CONFIG) -> IspConfig:
    """Load ISP configuration from YAML."""
    config_path = Path(path)
    if not config_path.exists():
        return IspConfig()
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    isp_classes = data.get("isp_classes", {})
    return IspConfig(
        segment_length_m=float(data.get("segment_length_m", 50.0)),
        defect_buffer_m=float(data.get("defect_buffer_m", 8.0)),
        min_score=float(data.get("min_score", 0.35)),
        lambda_decay=float(data.get("lambda_decay", 0.15)),
        class_weights={str(k): float(v) for k, v in data.get("class_weights", {}).items()},
        severity_factors={str(k): float(v) for k, v in data.get("severity_factors", {}).items()},
        good_min=float(isp_classes.get("good_min", 80.0)),
        fair_min=float(isp_classes.get("fair_min", 50.0)),
    )


def compute_isp(
    defects: list[tuple[str, str]],
    length_m: float,
    config: IspConfig | None = None,
) -> tuple[float, IspClass]:
    """Compute ISP in [0, 100] and health class (`good`, `fair`, `poor`) for a segment.

    `defects` is a list of `(cls, severity)` pairs for eligible defects along the segment.
    """
    if length_m <= 0:
        raise ValueError(f"Segment length_m must be > 0, got {length_m}")
    cfg = config or load_isp_config()

    weighted_sum = sum(cfg.weight_for(cls) * cfg.severity_factor(sev) for cls, sev in defects)
    density_per_100m = weighted_sum / (length_m / 100.0)
    isp = round(100.0 * math.exp(-cfg.lambda_decay * density_per_100m), 1)
    isp = max(0.0, min(100.0, isp))

    if isp >= cfg.good_min:
        cls_label: IspClass = "good"
    elif isp >= cfg.fair_min:
        cls_label = "fair"
    else:
        cls_label = "poor"
    return isp, cls_label


def split_linestring_segments(
    line_wgs84: LineString,
    *,
    segment_length_m: float = 50.0,
    min_tail_m: float = 1.0,
) -> list[tuple[LineString, float]]:
    """Split a WGS84 LineString into metric segments of `segment_length_m` meters using UTM."""
    if line_wgs84.is_empty or len(line_wgs84.coords) < _MIN_LINESTRING_POINTS:
        return []
    lon0, lat0 = line_wgs84.coords[0][:2]
    epsg, fwd = to_utm_transformer(lat0, lon0)
    inv = from_utm_transformer(epsg)
    line_utm = transform_geometry(line_wgs84, fwd)
    total_len = float(line_utm.length)
    if total_len < min_tail_m:
        return []

    segments: list[tuple[LineString, float]] = []
    start = 0.0
    while start < total_len:
        end = min(total_len, start + segment_length_m)
        seg_len = end - start
        if seg_len < min_tail_m and segments:
            break
        sub_utm = substring(line_utm, start, end)
        if isinstance(sub_utm, LineString) and len(sub_utm.coords) >= _MIN_LINESTRING_POINTS:
            sub_wgs84 = transform_geometry(sub_utm, inv)
            segments.append((sub_wgs84, round(seg_len, 3)))
        start = end
    return segments
