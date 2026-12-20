"""Inspection, frame upload metadata, and async job schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .primitives import GeoSource, Strict


class InspectionCreate(Strict):
    """Payload to create a new inspection session."""

    name: str = Field(min_length=1, max_length=200)
    source: Literal["smartphone", "dashcam", "mapillary", "dataset"]
    started_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class Inspection(InspectionCreate):
    """Persisted inspection representation."""

    id: str
    status: Literal["open", "processing", "done", "failed"]
    n_frames: int = 0
    n_observations: int = 0
    created_at: datetime


class FrameUploadMeta(Strict):
    """Form fields accompanying a multipart frame image upload."""

    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)
    captured_at: datetime | None = None
    geo_source: GeoSource | None = None


class JobStatus(Strict):
    """Status of an asynchronous background job."""

    id: str
    kind: Literal["video_ingest", "mapillary_ingest", "recompute_isp"]
    status: Literal["queued", "running", "done", "failed"]
    progress: float = Field(ge=0, le=1)
    error: str | None = None
