"""Pydantic v2 contracts for Road Inspection GIS."""

from .primitives import (
    BBox,
    DefectClass,
    DefectStatus,
    GeoPoint,
    GeoSource,
    QualityReport,
    ReviewStatus,
    Severity,
    Strict,
    SuperClass,
)
from .geojson import Feature, FeatureCollection, GeoJSONMetadata, LineStringGeometry, PointGeometry
from .inference import Detection, FrameResult, PredictResponse
from .inspection import FrameUploadMeta, Inspection, InspectionCreate, JobStatus
from .model_card import ModelCard
from .review import ReviewDecision, ReviewItem

__all__ = [
    "BBox",
    "DefectClass",
    "DefectStatus",
    "Detection",
    "Feature",
    "FeatureCollection",
    "FrameResult",
    "FrameUploadMeta",
    "GeoJSONMetadata",
    "GeoPoint",
    "GeoSource",
    "Inspection",
    "InspectionCreate",
    "JobStatus",
    "LineStringGeometry",
    "ModelCard",
    "PointGeometry",
    "PredictResponse",
    "QualityReport",
    "ReviewDecision",
    "ReviewItem",
    "ReviewStatus",
    "Severity",
    "Strict",
    "SuperClass",
]
