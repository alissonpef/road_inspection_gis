"""Domain primitive enums and base value objects."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DefectClass(StrEnum):
    """Canonical fine-grained road defect classes."""

    CRACK_LONGITUDINAL = "crack_longitudinal"
    CRACK_TRANSVERSE = "crack_transverse"
    CRACK_ALLIGATOR = "crack_alligator"
    POTHOLE = "pothole"
    PATCH = "patch"  # P1/P2, disabled by configuration by default


class SuperClass(StrEnum):
    """Super-classes used for cross-dataset evaluation and deduplication."""

    CRACK = "crack"
    POTHOLE = "pothole"
    PATCH = "patch"


class Severity(StrEnum):
    """Heuristic defect severity tiers."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class GeoSource(StrEnum):
    """Origin of the geographic coordinates attached to a frame."""

    EXIF = "exif"
    GPX = "gpx"
    MAPILLARY = "mapillary"
    MANUAL = "manual"
    SYNTHETIC = "synthetic"


class ReviewStatus(StrEnum):
    """Human-in-the-loop review status of an observation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    RELABELED = "relabeled"
    AUTO_ACCEPTED = "auto_accepted"


class DefectStatus(StrEnum):
    """Lifecycle status of an aggregated road defect."""

    OPEN = "open"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    REPAIRED_SUSPECTED = "repaired_suspected"


class Strict(BaseModel):
    """Base schema rejecting unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=False)


class BBox(Strict):
    """Normalized [0, 1] bounding box with top-left origin."""

    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)
    x2: float = Field(ge=0, le=1)
    y2: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _check(self) -> BBox:
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Degenerate bbox: x2 > x1 and y2 > y1 are required")
        return self


class GeoPoint(Strict):
    """WGS84 geographic point with optional accuracy and heading."""

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)


class QualityReport(Strict):
    """Image quality assessment output."""

    blur_laplacian_var: float = Field(ge=0)
    brightness_mean: float = Field(ge=0, le=255)
    saturated_ratio: float = Field(ge=0, le=1)
    is_usable: bool
    reasons: list[Literal["blurry", "too_dark", "too_bright", "saturated"]] = Field(
        default_factory=list
    )
