"""Shared API router helpers: UUID parsing, GeoJSON responses, metrics, and streaming."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import Request, UploadFile
from numpy.typing import NDArray

from asfalto.api.errors import ApiError
from asfalto.api.metrics import DETECTIONS_TOTAL, INFERENCE_SECONDS
from asfalto.config import Settings
from asfalto.inference.pipeline import InferencePipeline
from asfalto.schemas.geojson import Feature, FeatureCollection, GeoJSONMetadata
from asfalto.schemas.inference import PredictResponse

_UPLOAD_CHUNK_BYTES = 1024 * 1024


def parse_uuid_or_404(raw_id: str, label: str = "id") -> uuid.UUID:
    """Parse a UUID string or raise `ApiError(404, NOT_FOUND)`."""
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise ApiError(404, "NOT_FOUND", f"Invalid {label}: {raw_id}") from exc


def remap_roi_y(y1: float, y2: float) -> tuple[float, float] | None:
    """Remap normalized y coordinates from full frame `[0.5, 1.0]` to ROI-cropped `[0, 1]`."""
    ny1 = max(0.0, min(1.0, (y1 - 0.5) * 2.0))
    ny2 = max(0.0, min(1.0, (y2 - 0.5) * 2.0))
    if ny2 <= ny1:
        return None
    return ny1, ny2


def run_timed_prediction(
    pipeline: InferencePipeline,
    bgr_image: NDArray[np.uint8],
    *,
    score_threshold: float | None = None,
) -> PredictResponse:
    """Run inference pipeline and record Prometheus latency and class counters."""
    t0 = time.perf_counter()
    resp = pipeline.predict(bgr_image, score_threshold=score_threshold)
    INFERENCE_SECONDS.observe(time.perf_counter() - t0)
    for det in resp.detections:
        DETECTIONS_TOTAL.labels(cls=det.cls.value).inc()
    return resp


def build_geojson_collection(
    request: Request,
    settings: Settings,
    features: list[dict[str, Any]],
    *,
    extra_attributions: list[str] | None = None,
) -> dict[str, Any]:
    """Build and validate an RFC 7946 FeatureCollection with standard metadata."""
    pipeline = getattr(request.app.state, "pipeline", None)
    model_versions = pipeline.model_versions if pipeline is not None else {}
    attributions = sorted(set(extra_attributions or []) | {settings.map_attribution})
    collection = FeatureCollection(
        metadata=GeoJSONMetadata(
            generated_at=datetime.now(UTC).isoformat(),
            model_versions=model_versions,
            attribution=attributions,
        ),
        features=[Feature.model_validate(feat) for feat in features],
    )
    return collection.model_dump(mode="json")


def stream_upload_to_file(upload: UploadFile, dest_path: Path, max_bytes: int) -> int:
    """Stream an uploaded file to disk in chunks while enforcing `max_bytes`."""
    total = 0
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with dest_path.open("wb") as out:
        while True:
            chunk = upload.file.read(_UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                out.close()
                dest_path.unlink(missing_ok=True)
                raise ApiError(
                    413,
                    "PAYLOAD_TOO_LARGE",
                    f"Upload exceeds {max_bytes // (1024 * 1024)} MB limit.",
                )
            out.write(chunk)
    if total == 0:
        dest_path.unlink(missing_ok=True)
        raise ApiError(422, "EMPTY_FILE", "Uploaded file is empty.")
    return total
