"""Inference request/response schemas."""

from __future__ import annotations

from pydantic import Field

from .primitives import (
    BBox,
    DefectClass,
    GeoPoint,
    GeoSource,
    QualityReport,
    Severity,
    Strict,
    SuperClass,
)


class Detection(Strict):
    """Single detected road defect."""

    cls: DefectClass
    super_cls: SuperClass
    score: float = Field(ge=0, le=1)
    bbox: BBox
    severity: Severity


class PredictResponse(Strict):
    """Stateless prediction response."""

    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    quality: QualityReport
    detections: list[Detection]
    model_versions: dict[str, str]
    timings_ms: dict[str, float]


class FrameResult(PredictResponse):
    """Persisted frame inference response inside an inspection."""

    frame_id: str
    inspection_id: str
    captured_at: str | None
    location: GeoPoint | None
    geo_source: GeoSource | None
    observation_ids: list[str]
