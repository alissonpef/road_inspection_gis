"""FastAPI dependencies: API key guard, image validation, pipeline access, and bbox parsing."""

from __future__ import annotations

from typing import Annotated

import cv2
import numpy as np
from fastapi import Depends, Header, Request, UploadFile
from numpy.typing import NDArray

from asfalto.api.errors import ApiError
from asfalto.config import Settings, get_settings
from asfalto.inference.pipeline import InferencePipeline

ALLOWED_IMAGE_MIME = {"image/jpeg", "image/jpg", "image/png"}
_BBOX_PARTS = 4
_MAX_LON = 180.0
_MAX_LAT = 90.0


def require_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Enforce `X-API-Key` header on write routes whenever `API_KEY` is configured."""
    if settings.api_key and x_api_key != settings.api_key:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or missing X-API-Key header.")


def get_pipeline(request: Request) -> InferencePipeline:
    """Retrieve the loaded ONNX InferencePipeline from app state."""
    pipeline: InferencePipeline | None = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise ApiError(503, "MODELS_NOT_LOADED", "Inference models are not loaded.")
    return pipeline


def read_and_validate_image(
    upload: UploadFile,
    settings: Settings,
) -> tuple[bytes, NDArray[np.uint8]]:
    """Read multipart image upload, enforce MIME/size limit, and decode BGR array."""
    content_type = (upload.content_type or "").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_IMAGE_MIME:
        raise ApiError(
            415,
            "UNSUPPORTED_MEDIA_TYPE",
            f"Unsupported image MIME '{content_type}'. Allowed: image/jpeg, image/png.",
        )

    raw = upload.file.read()
    max_bytes = settings.max_image_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise ApiError(
            413,
            "PAYLOAD_TOO_LARGE",
            f"Image exceeds {settings.max_image_upload_mb} MB upload limit.",
        )
    if not raw:
        raise ApiError(422, "EMPTY_FILE", "Uploaded image file is empty.")

    arr = np.frombuffer(raw, dtype=np.uint8)
    decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if decoded is None:
        raise ApiError(422, "INVALID_IMAGE", "Could not decode image bytes as JPEG or PNG.")
    bgr: NDArray[np.uint8] = np.asarray(decoded, dtype=np.uint8)
    return raw, bgr


def parse_bbox_param(bbox: str) -> tuple[float, float, float, float]:
    """Parse `minLon,minLat,maxLon,maxLat` query string into validated WGS84 floats."""
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != _BBOX_PARTS:
        raise ApiError(422, "INVALID_BBOX", "bbox must have 4 comma-separated floats.")
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise ApiError(422, "INVALID_BBOX", "bbox coordinates must be valid numbers.") from exc
    if not (
        -_MAX_LON <= min_lon < max_lon <= _MAX_LON and -_MAX_LAT <= min_lat < max_lat <= _MAX_LAT
    ):
        raise ApiError(
            422,
            "INVALID_BBOX",
            "bbox must satisfy -180<=minLon<maxLon<=180 and -90<=minLat<maxLat<=90.",
        )
    return min_lon, min_lat, max_lon, max_lat
