"""Shared frame persistence, privacy transform, and observation creation service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from geoalchemy2.elements import WKTElement
from numpy.typing import NDArray
from sqlalchemy.orm import Session

from asfalto.config import Settings
from asfalto.db.models import FrameORM, ObservationORM
from asfalto.inference.pipeline import InferencePipeline
from asfalto.privacy.anonymizer import apply_privacy_transform
from asfalto.schemas.primitives import GeoPoint, GeoSource
from asfalto.schemas.inference import PredictResponse

_WIN_URI_PREFIX_LEN = 3


@dataclass(frozen=True)
class FramePersistInput:
    """Validated frame payload and metadata ready for privacy transform and DB storage."""

    inspection_id: uuid.UUID
    seq: int
    img_sha256: str
    bgr_image: NDArray[np.uint8]
    prediction: PredictResponse
    model_version_id: int
    point: GeoPoint | None
    geo_source: GeoSource | None
    captured_at: datetime | None
    attribution: str | None = None
    external_id: str | None = None
    obs_points: list[GeoPoint | None] | None = None


def persist_frame_and_observations(
    session: Session,
    item: FramePersistInput,
    settings: Settings,
) -> tuple[FrameORM, list[ObservationORM]]:
    """Apply configured privacy transform, save JPEG to disk, and add Frame+Observation rows."""
    persist_img, privacy_blurred = apply_privacy_transform(
        item.bgr_image,
        mode=settings.privacy_mode,
        top_ratio=settings.roi_top_ratio,
        egoblur_dir=settings.egoblur_models_dir,
    )
    out_dir = settings.frames_dir.resolve() / str(item.inspection_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{item.img_sha256}.jpg"
    cv2.imwrite(
        str(out_path),
        persist_img,
        [int(cv2.IMWRITE_JPEG_QUALITY), settings.jpeg_persist_quality],
    )

    frame_geom = (
        WKTElement(f"POINT({item.point.lon} {item.point.lat})", srid=4326)
        if item.point is not None
        else None
    )
    frame_row = FrameORM(
        inspection_id=item.inspection_id,
        seq=item.seq,
        captured_at=item.captured_at,
        geom=frame_geom,
        geo_source=item.geo_source.value if item.geo_source is not None else None,
        gps_accuracy_m=item.point.accuracy_m if item.point is not None else None,
        heading_deg=item.point.heading_deg if item.point is not None else None,
        image_uri=out_path.as_uri(),
        image_sha256=item.img_sha256,
        width=item.prediction.image_width,
        height=item.prediction.image_height,
        blur_var=item.prediction.quality.blur_laplacian_var,
        brightness_mean=item.prediction.quality.brightness_mean,
        is_usable=item.prediction.quality.is_usable,
        privacy_mode=settings.privacy_mode,
        privacy_blurred=privacy_blurred,
        attribution=item.attribution,
        external_id=item.external_id,
    )
    session.add(frame_row)
    session.flush()

    obs_rows: list[ObservationORM] = []
    for idx, det in enumerate(item.prediction.detections):
        pt = item.obs_points[idx] if item.obs_points and idx < len(item.obs_points) else item.point
        obs_geom = (
            WKTElement(f"POINT({pt.lon} {pt.lat})", srid=4326) if pt is not None else frame_geom
        )
        rev_status = "auto_accepted" if det.score >= settings.auto_accept_threshold else "pending"
        obs_rows.append(
            ObservationORM(
                frame_id=frame_row.id,
                cls=det.cls.value,
                super_cls=det.super_cls.value,
                score=det.score,
                x1=det.bbox.x1,
                y1=det.bbox.y1,
                x2=det.bbox.x2,
                y2=det.bbox.y2,
                severity=det.severity.value,
                geom=obs_geom,
                model_version_id=item.model_version_id,
                review_status=rev_status,
            )
        )
    if obs_rows:
        session.add_all(obs_rows)
        session.flush()
    return frame_row, obs_rows


def resolve_pipeline_prediction(
    pipeline: InferencePipeline,
    bgr_image: NDArray[np.uint8],
    score_threshold: float | None = None,
) -> PredictResponse:
    """Run inference pipeline on a decoded BGR frame."""
    return pipeline.predict(bgr_image, score_threshold=score_threshold)


def image_path_from_uri(uri: str) -> Path:
    """Convert a `file://` URI (POSIX or Windows) or plain path string into a `Path`."""
    if uri.startswith("file://"):
        raw = uri[len("file://") :]
        if len(raw) >= _WIN_URI_PREFIX_LEN and raw[0] == "/" and raw[2] == ":":
            raw = raw[1:]
        return Path(raw)
    return Path(uri)
