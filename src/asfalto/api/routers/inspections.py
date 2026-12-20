"""Inspection lifecycle, frame upload, finalization, and frame image serving endpoints."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Annotated, Literal, cast

import cv2
import gpxpy.gpx
import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from geoalchemy2.elements import WKTElement
from numpy.typing import NDArray
from sqlalchemy import select
from sqlalchemy.orm import Session

from asfalto.api.deps import get_pipeline, read_and_validate_image, require_api_key
from asfalto.api.errors import ApiError
from asfalto.api.responses import (
    parse_uuid_or_404,
    remap_roi_y,
    run_timed_prediction,
    stream_upload_to_file,
)
from asfalto.config import Settings, get_settings
from asfalto.db.finalize import FinalizeOptions, finalize_inspection
from asfalto.db.inspections_repo import (
    create_inspection,
    ensure_model_version,
    get_inspection_with_counts,
    next_frame_seq,
)
from asfalto.db.models import FrameORM, InspectionORM, JobORM, ObservationORM
from asfalto.db.session import get_session
from asfalto.geo.exif import extract_exif_geo
from asfalto.geo.gpx import parse_gpx
from asfalto.geo.isp import load_isp_config
from asfalto.inference.overlay import render_overlay
from asfalto.inference.pipeline import InferencePipeline
from asfalto.ingest.frame_service import (
    FramePersistInput,
    image_path_from_uri,
    persist_frame_and_observations,
)
from asfalto.ingest.video import VideoIngestRequest, process_video_job
from asfalto.schemas.primitives import BBox, DefectClass, GeoPoint, GeoSource, Severity, SuperClass
from asfalto.schemas.inference import Detection, FrameResult
from asfalto.schemas.inspection import Inspection, InspectionCreate, JobStatus

router = APIRouter(prefix="/v1", tags=["inspections"])
InspectionSource = Literal["smartphone", "dashcam", "mapillary", "dataset"]
InspectionState = Literal["open", "processing", "done", "failed"]


def _to_inspection_schema(insp: InspectionORM, n_frames: int, n_obs: int) -> Inspection:
    return Inspection(
        id=str(insp.id),
        name=insp.name,
        source=cast(InspectionSource, insp.source),
        started_at=insp.started_at,
        notes=insp.notes,
        status=cast(InspectionState, insp.status),
        n_frames=n_frames,
        n_observations=n_obs,
        created_at=insp.created_at,
    )


class _FrameGeoForm:
    def __init__(
        self,
        lat: Annotated[float | None, Form()] = None,
        lon: Annotated[float | None, Form()] = None,
        heading_deg: Annotated[float | None, Form()] = None,
        captured_at: Annotated[datetime | None, Form()] = None,
        geo_source: Annotated[GeoSource | None, Form()] = None,
    ) -> None:
        self.lat = lat
        self.lon = lon
        self.heading_deg = heading_deg
        self.captured_at = captured_at
        self.geo_source = geo_source


class _FrameUploadInput:
    def __init__(
        self,
        image: Annotated[UploadFile, File(...)],
        geo: Annotated[_FrameGeoForm, Depends()],
        attribution: Annotated[str | None, Form()] = None,
        external_id: Annotated[str | None, Form()] = None,
        score_threshold: Annotated[float | None, Query(ge=0.0, le=1.0)] = None,
    ) -> None:
        self.image = image
        self.geo = geo
        self.attribution = attribution
        self.external_id = external_id
        self.score_threshold = score_threshold


class _VideoUploadForm:
    def __init__(
        self,
        video: Annotated[UploadFile, File(...)],
        sample_every_m: Annotated[float, Form(gt=0.0)] = 5.0,
        clock_offset_s: Annotated[float, Form()] = 0.0,
    ) -> None:
        self.video = video
        self.sample_every_m = sample_every_m
        self.clock_offset_s = clock_offset_s


def _resolve_georeference(
    raw_bytes: bytes,
    geo: _FrameGeoForm,
) -> tuple[GeoPoint, GeoSource, datetime | None]:
    exif_point, exif_dt = extract_exif_geo(raw_bytes)
    resolved_dt = geo.captured_at or exif_dt
    if geo.lat is not None and geo.lon is not None:
        return (
            GeoPoint(lat=geo.lat, lon=geo.lon, heading_deg=geo.heading_deg),
            geo.geo_source or GeoSource.MANUAL,
            resolved_dt,
        )
    if exif_point is not None:
        heading = geo.heading_deg if geo.heading_deg is not None else exif_point.heading_deg
        return (
            GeoPoint(lat=exif_point.lat, lon=exif_point.lon, heading_deg=heading),
            geo.geo_source or GeoSource.EXIF,
            resolved_dt,
        )
    raise ApiError(
        422,
        "NO_GEOREFERENCE",
        "Image has no EXIF GPS and no lat/lon coordinates were provided.",
    )


@router.post(
    "/inspections",
    response_model=Inspection,
    status_code=201,
    dependencies=[Depends(require_api_key)],
)
def post_inspection(
    payload: InspectionCreate,
    session: Annotated[Session, Depends(get_session)],
) -> Inspection:
    """Create a new inspection session."""
    insp = create_inspection(session, payload)
    return _to_inspection_schema(insp, 0, 0)


@router.get("/inspections/{inspection_id}", response_model=Inspection)
def get_inspection(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
) -> Inspection:
    """Fetch inspection metadata and frame/observation counts."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    res = get_inspection_with_counts(session, uid)
    if res is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")
    insp, n_frames, n_obs = res
    return _to_inspection_schema(insp, n_frames, n_obs)


@router.post(
    "/inspections/{inspection_id}/frames",
    response_model=FrameResult,
    status_code=201,
    dependencies=[Depends(require_api_key)],
)
def upload_frame(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    pipeline: Annotated[InferencePipeline, Depends(get_pipeline)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: Annotated[_FrameUploadInput, Depends()],
) -> FrameResult:
    """Upload one road image to an inspection, run inference, apply privacy, and persist."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    if session.get(InspectionORM, uid) is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")

    raw_bytes, bgr = read_and_validate_image(payload.image, settings)
    resolved_point, resolved_source, resolved_dt = _resolve_georeference(raw_bytes, payload.geo)

    img_sha = hashlib.sha256(raw_bytes).hexdigest()
    existing = session.execute(
        select(FrameORM.id).where(
            FrameORM.inspection_id == uid,
            FrameORM.image_sha256 == img_sha,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(
            409,
            "DUPLICATE_FRAME",
            f"Frame with sha256={img_sha[:12]} already exists in inspection {inspection_id}.",
        )

    pred = run_timed_prediction(pipeline, bgr, score_threshold=payload.score_threshold)
    mv = ensure_model_version(session, pipeline.detector.card)
    frame_row, obs_rows = persist_frame_and_observations(
        session,
        FramePersistInput(
            inspection_id=uid,
            seq=next_frame_seq(session, uid),
            img_sha256=img_sha,
            bgr_image=bgr,
            prediction=pred,
            model_version_id=mv.id,
            point=resolved_point,
            geo_source=resolved_source,
            captured_at=resolved_dt,
            attribution=payload.attribution,
            external_id=payload.external_id,
        ),
        settings,
    )
    session.commit()

    return FrameResult(
        **pred.model_dump(),
        frame_id=str(frame_row.id),
        inspection_id=str(uid),
        captured_at=resolved_dt.isoformat() if resolved_dt is not None else None,
        location=resolved_point,
        geo_source=resolved_source,
        observation_ids=[str(o.id) for o in obs_rows],
    )


@router.post(
    "/inspections/{inspection_id}/finalize",
    response_model=Inspection,
    dependencies=[Depends(require_api_key)],
)
def post_finalize_inspection(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Inspection:
    """Finalize an inspection: deduplicate observations, merge history, compute 50 m ISP."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    if session.get(InspectionORM, uid) is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")

    isp_cfg = load_isp_config(settings.configs_dir / "isp.yaml")
    finalize_inspection(
        session,
        uid,
        FinalizeOptions(isp_config=isp_cfg, osm_snap_radius_m=settings.osm_snap_radius_m),
    )
    res = get_inspection_with_counts(session, uid)
    if res is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")
    insp, n_frames, n_obs = res
    return _to_inspection_schema(insp, n_frames, n_obs)


def _build_overlay_detections(session: Session, frame: FrameORM) -> list[Detection]:
    obs_rows = session.execute(
        select(ObservationORM).where(ObservationORM.frame_id == frame.id)
    ).scalars()
    dets: list[Detection] = []
    for obs in obs_rows:
        y1, y2 = obs.y1, obs.y2
        if frame.privacy_mode == "roi_crop":
            remapped = remap_roi_y(y1, y2)
            if remapped is None:
                continue
            y1, y2 = remapped
        dets.append(
            Detection(
                cls=DefectClass(obs.cls),
                super_cls=SuperClass(obs.super_cls),
                score=obs.score,
                bbox=BBox(x1=obs.x1, y1=y1, x2=obs.x2, y2=y2),
                severity=Severity(obs.severity),
            )
        )
    return dets


@router.get("/frames/{frame_id}/image")
def get_frame_image(
    frame_id: str,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    overlay: Annotated[bool, Query()] = False,
) -> Response:
    """Return persisted JPEG frame (optionally with observation bboxes overlaid)."""
    uid = parse_uuid_or_404(frame_id, "frame_id")
    frame = session.get(FrameORM, uid)
    if frame is None:
        raise ApiError(404, "NOT_FOUND", f"Frame not found: {frame_id}")

    img_path = image_path_from_uri(frame.image_uri)
    if not img_path.exists():
        raise ApiError(404, "IMAGE_NOT_FOUND", f"Persisted image file missing for frame {frame_id}")
    if not overlay:
        return Response(content=img_path.read_bytes(), media_type="image/jpeg")

    decoded = cv2.imread(str(img_path))
    if decoded is None:
        raise ApiError(500, "IMAGE_DECODE_FAILED", "Could not decode persisted frame image.")

    bgr: NDArray[np.uint8] = np.asarray(decoded, dtype=np.uint8)
    rendered = render_overlay(bgr, _build_overlay_detections(session, frame))
    ok, encoded = cv2.imencode(
        ".jpg",
        rendered,
        [int(cv2.IMWRITE_JPEG_QUALITY), settings.jpeg_persist_quality],
    )
    if not ok:
        raise ApiError(500, "ENCODE_FAILED", "Failed to encode frame overlay JPEG.")
    return Response(content=encoded.tobytes(), media_type="image/jpeg")


@router.post(
    "/inspections/{inspection_id}/track",
    status_code=201,
    dependencies=[Depends(require_api_key)],
)
def upload_gpx_track(
    inspection_id: str,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    gpx: Annotated[UploadFile, File(...)],
) -> dict[str, int | str | None]:
    """Attach a GPX track to an inspection for video-frame time/distance synchronization."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    insp = session.get(InspectionORM, uid)
    if insp is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")

    raw_xml = gpx.file.read()
    try:
        parsed = parse_gpx(raw_xml)
    except (ValueError, UnicodeDecodeError, gpxpy.gpx.GPXException) as exc:
        raise ApiError(422, "INVALID_GPX", f"Failed to parse GPX track: {exc}") from exc

    insp.track = WKTElement(parsed.linestring.wkt, srid=4326)
    out_dir = settings.frames_dir.resolve() / str(uid)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "track.gpx").write_bytes(raw_xml)
    session.commit()

    return {
        "n_points": len(parsed.points),
        "start": parsed.start_time.isoformat() if parsed.start_time else None,
        "end": parsed.end_time.isoformat() if parsed.end_time else None,
    }


class _VideoRuntimeDeps:
    def __init__(
        self,
        session: Annotated[Session, Depends(get_session)],
        pipeline: Annotated[InferencePipeline, Depends(get_pipeline)],
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> None:
        self.session = session
        self.pipeline = pipeline
        self.settings = settings


@router.post(
    "/inspections/{inspection_id}/video",
    response_model=JobStatus,
    status_code=202,
    dependencies=[Depends(require_api_key)],
)
def upload_video(
    inspection_id: str,
    background_tasks: BackgroundTasks,
    deps: Annotated[_VideoRuntimeDeps, Depends()],
    form: Annotated[_VideoUploadForm, Depends()],
) -> JobStatus:
    """Upload MP4 video and enqueue background GPX-synced ingestion."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    if deps.session.get(InspectionORM, uid) is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")

    out_dir = deps.settings.frames_dir.resolve() / str(uid)
    video_path = out_dir / f"video_{uuid.uuid4().hex[:8]}.mp4"
    stream_upload_to_file(
        form.video,
        video_path,
        deps.settings.max_video_upload_mb * 1024 * 1024,
    )
    gpx_path = out_dir / "track.gpx"

    job = JobORM(
        kind="video_ingest",
        status="queued",
        progress=0.0,
        payload={
            "inspection_id": str(uid),
            "sample_every_m": form.sample_every_m,
            "clock_offset_s": form.clock_offset_s,
            "video_path": str(video_path),
        },
    )
    deps.session.add(job)
    deps.session.commit()
    deps.session.refresh(job)

    req = VideoIngestRequest(
        job_id=job.id,
        inspection_id=uid,
        video_path=video_path,
        gpx_path=gpx_path if gpx_path.exists() else None,
        sample_every_m=form.sample_every_m,
        clock_offset_s=form.clock_offset_s,
    )
    background_tasks.add_task(process_video_job, req, deps.pipeline, deps.settings)

    return JobStatus(id=str(job.id), kind="video_ingest", status="queued", progress=0.0, error=None)
