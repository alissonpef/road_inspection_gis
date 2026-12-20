"""Asynchronous video + GPX distance-sampled ingestion worker."""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from asfalto.config import Settings
from asfalto.db.finalize import FinalizeOptions, finalize_inspection
from asfalto.db.inspections_repo import ensure_model_version, next_frame_seq
from asfalto.db.models import FrameORM, InspectionORM, JobORM
from asfalto.db.session import make_session_factory
from asfalto.geo.gpx import parse_gpx, sample_gpx_offsets_by_distance
from asfalto.geo.isp import load_isp_config
from asfalto.geo.projection import project_defect_location
from asfalto.inference.pipeline import InferencePipeline
from asfalto.ingest.frame_service import FramePersistInput, persist_frame_and_observations
from asfalto.schemas.primitives import GeoPoint, GeoSource
from asfalto.schemas.inference import PredictResponse

logger = logging.getLogger(__name__)
SampleEntry = tuple[float, datetime, GeoPoint | None, GeoSource]


@dataclass(frozen=True)
class VideoIngestRequest:
    """Parameters describing a queued video + optional GPX ingestion job."""

    job_id: uuid.UUID
    inspection_id: uuid.UUID
    video_path: Path
    gpx_path: Path | None
    sample_every_m: float
    clock_offset_s: float


def _build_sample_plan(
    req: VideoIngestRequest,
    duration_s: float,
    settings: Settings,
) -> list[SampleEntry]:
    if req.gpx_path is not None and req.gpx_path.exists():
        track = parse_gpx(req.gpx_path.read_bytes())
        gpx_samples = sample_gpx_offsets_by_distance(track, sample_every_m=req.sample_every_m)
        return [
            (
                max(0.0, min(duration_s, elapsed_s + req.clock_offset_s)),
                ts,
                pt,
                GeoSource.GPX,
            )
            for elapsed_s, ts, pt in gpx_samples
            if 0.0 <= (elapsed_s + req.clock_offset_s) <= max(duration_s, 0.1)
        ]

    plan: list[SampleEntry] = []
    t = 0.0
    base_ts = datetime.now(UTC)
    while t <= duration_s:
        plan.append((t, base_ts + timedelta(seconds=t), None, GeoSource.MANUAL))
        t += settings.video_fallback_step_s
    return plan


def _project_observation_points(
    pred: PredictResponse,
    geo_pt: GeoPoint | None,
) -> list[GeoPoint | None]:
    if geo_pt is None or geo_pt.heading_deg is None:
        return [geo_pt for _ in pred.detections]
    points: list[GeoPoint | None] = []
    for det in pred.detections:
        d_lat, d_lon = project_defect_location(
            camera_lat=geo_pt.lat,
            camera_lon=geo_pt.lon,
            heading_deg=geo_pt.heading_deg,
            bbox=det.bbox,
        )
        points.append(GeoPoint(lat=d_lat, lon=d_lon))
    return points


def _encode_frame_sha256(bgr: NDArray[np.uint8], jpeg_quality: int) -> str | None:
    ok_enc, raw_buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
    if not ok_enc:
        return None
    return hashlib.sha256(raw_buf.tobytes()).hexdigest()


def _ingest_sampled_frames(
    session: Session,
    cap: cv2.VideoCapture,
    req: VideoIngestRequest,
    pipeline: InferencePipeline,
    settings: Settings,
) -> None:
    fps = float(cap.get(cv2.CAP_PROP_FPS) or settings.video_fallback_fps)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration_s = total_frames / fps if fps > 0 else 0.0
    plan = _build_sample_plan(req, duration_s, settings)
    if not plan:
        raise RuntimeError("No video frames aligned with GPX track duration.")

    mv = ensure_model_version(session, pipeline.detector.card)
    seq = next_frame_seq(session, req.inspection_id)
    job = session.get(JobORM, req.job_id)

    for idx, (offset_s, captured_at, geo_pt, geo_src) in enumerate(plan):
        frame_num = min(max(0, round(offset_s * fps)), max(0, total_frames - 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ok, raw_frame = cap.read()
        if not ok or raw_frame is None:
            continue
        bgr: NDArray[np.uint8] = np.asarray(raw_frame, dtype=np.uint8)
        img_sha = _encode_frame_sha256(bgr, settings.jpeg_persist_quality)
        if img_sha is None:
            continue
        exists = session.execute(
            select(FrameORM.id).where(
                FrameORM.inspection_id == req.inspection_id,
                FrameORM.image_sha256 == img_sha,
            )
        ).scalar_one_or_none()
        if exists is not None:
            continue

        pred = pipeline.predict(bgr)
        persist_frame_and_observations(
            session,
            FramePersistInput(
                inspection_id=req.inspection_id,
                seq=seq,
                img_sha256=img_sha,
                bgr_image=bgr,
                prediction=pred,
                model_version_id=mv.id,
                point=geo_pt,
                geo_source=geo_src if geo_pt is not None else None,
                captured_at=captured_at,
                obs_points=_project_observation_points(pred, geo_pt),
            ),
            settings,
        )
        seq += 1
        if job is not None:
            job.progress = round(0.1 + 0.75 * ((idx + 1) / len(plan)), 3)
        session.commit()


def _run_video_pipeline(
    session: Session,
    req: VideoIngestRequest,
    pipeline: InferencePipeline,
    settings: Settings,
) -> None:
    cap = cv2.VideoCapture(str(req.video_path))
    try:
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video file: {req.video_path}")
        _ingest_sampled_frames(session, cap, req, pipeline, settings)
    finally:
        cap.release()

    isp_cfg = load_isp_config(settings.configs_dir / "isp.yaml")
    finalize_inspection(
        session,
        req.inspection_id,
        FinalizeOptions(isp_config=isp_cfg, osm_snap_radius_m=settings.osm_snap_radius_m),
    )


def _mark_job_failed(session: Session, req: VideoIngestRequest, exc: Exception) -> None:
    session.rollback()
    job = session.get(JobORM, req.job_id)
    if job is not None:
        job.status = "failed"
        job.error = str(exc)[:1000]
    insp = session.get(InspectionORM, req.inspection_id)
    if insp is not None:
        insp.status = "failed"
    session.commit()


def process_video_job(
    req: VideoIngestRequest,
    pipeline: InferencePipeline,
    settings: Settings,
) -> None:
    """Background worker extracting frames along GPX track, running inference, and finalizing."""
    factory = make_session_factory(settings.database_url)
    with factory() as session:
        job = session.get(JobORM, req.job_id)
        if job is None:
            return
        job.status = "running"
        job.progress = 0.05
        insp = session.get(InspectionORM, req.inspection_id)
        if insp is not None:
            insp.status = "processing"
        session.commit()

        try:
            _run_video_pipeline(session, req, pipeline, settings)
            done_job = session.get(JobORM, req.job_id)
            if done_job is not None:
                done_job.status = "done"
                done_job.progress = 1.0
                done_job.error = None
                session.commit()
            logger.info("Video ingest job %s completed for %s", req.job_id, req.inspection_id)
        except (OSError, RuntimeError, ValueError, SQLAlchemyError) as exc:
            logger.exception("Video ingest job %s failed", req.job_id)
            _mark_job_failed(session, req, exc)
