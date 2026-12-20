"""Async background job status endpoint (`GET /v1/jobs/{id}`)."""

from __future__ import annotations

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from asfalto.api.errors import ApiError
from asfalto.api.responses import parse_uuid_or_404
from asfalto.db.models import JobORM
from asfalto.db.session import get_session
from asfalto.schemas.inspection import JobStatus

router = APIRouter(prefix="/v1", tags=["jobs"])
JobKind = Literal["video_ingest", "mapillary_ingest", "recompute_isp"]
JobState = Literal["queued", "running", "done", "failed"]


@router.get("/jobs/{job_id}", response_model=JobStatus)
def get_job_status(
    job_id: str,
    session: Annotated[Session, Depends(get_session)],
) -> JobStatus:
    """Return status and progress of an asynchronous ingestion/processing job."""
    uid = parse_uuid_or_404(job_id, "job_id")
    job = session.get(JobORM, uid)
    if job is None:
        raise ApiError(404, "NOT_FOUND", f"Job not found: {job_id}")

    return JobStatus(
        id=str(job.id),
        kind=cast(JobKind, job.kind),
        status=cast(JobState, job.status),
        progress=max(0.0, min(1.0, float(job.progress))),
        error=job.error,
    )
