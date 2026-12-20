"""Human-in-the-Loop (HITL) review queue and decision endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from asfalto.api.deps import require_api_key
from asfalto.api.errors import ApiError
from asfalto.api.responses import parse_uuid_or_404
from asfalto.config import Settings, get_settings
from asfalto.data.classmap import load_class_map
from asfalto.db.defects_repo import count_active_defect_observations, list_pending_review_rows
from asfalto.db.models import DefectORM, ObservationORM, ReviewORM
from asfalto.db.session import get_session
from asfalto.schemas.primitives import BBox, DefectClass
from asfalto.schemas.review import ReviewDecision, ReviewItem

router = APIRouter(prefix="/v1", tags=["review"])
_TERMINAL_REVIEW_STATES = {"accepted", "rejected", "relabeled"}


class _ReviewQueueQuery:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        cls: Annotated[str | None, Query()] = None,
        min_score: Annotated[float | None, Query(ge=0.0, le=1.0)] = None,
        max_score: Annotated[float | None, Query(ge=0.0, le=1.0)] = None,
    ) -> None:
        self.limit = limit
        self.cls = cls
        self.min_score = min_score
        self.max_score = max_score


@router.get("/review/queue", response_model=list[ReviewItem])
def get_review_queue(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    query: Annotated[_ReviewQueueQuery, Depends()],
) -> list[ReviewItem]:
    """Return pending observations prioritized by uncertain score interval then newest."""
    rows = list_pending_review_rows(
        session,
        limit=query.limit,
        uncertain_bounds=(settings.review_uncertain_min, settings.review_uncertain_max),
        cls=query.cls,
        score_range=(query.min_score, query.max_score),
    )
    return [
        ReviewItem(
            observation_id=str(r["id"]),
            defect_id=str(r["defect_id"]) if r["defect_id"] else None,
            frame_id=str(r["frame_id"]),
            image_url=f"/v1/frames/{r['frame_id']}/image?overlay=true",
            cls=DefectClass(r["cls"]),
            score=round(float(r["score"]), 4),
            bbox=BBox(x1=r["x1"], y1=r["y1"], x2=r["x2"], y2=r["y2"]),
            captured_at=r["captured_at"],
            lat=float(r["lat"]) if r["lat"] is not None else None,
            lon=float(r["lon"]) if r["lon"] is not None else None,
        )
        for r in rows
    ]


def _apply_observation_decision(
    obs: ObservationORM,
    decision: ReviewDecision,
    settings: Settings,
) -> str | None:
    new_cls_val = decision.new_cls.value if decision.new_cls is not None else None
    if decision.action == "accept":
        obs.review_status = "accepted"
    elif decision.action == "reject":
        obs.review_status = "rejected"
    elif decision.action == "relabel" and new_cls_val is not None:
        cmap = load_class_map(settings.configs_dir / "classes.yaml")
        obs.review_status = "relabeled"
        obs.cls = new_cls_val
        obs.super_cls = cmap.super_class_of(new_cls_val)
    return new_cls_val


def _sync_defect_after_review(
    session: Session,
    obs: ObservationORM,
    decision: ReviewDecision,
    new_cls_val: str | None,
) -> str | None:
    if obs.defect_id is None:
        return None
    defect = session.get(DefectORM, obs.defect_id)
    if defect is None:
        return None
    if decision.action in {"accept", "relabel"}:
        defect.status = "confirmed"
        if decision.action == "relabel" and new_cls_val is not None:
            defect.cls = obs.cls
            defect.super_cls = obs.super_cls
    elif decision.action == "reject" and count_active_defect_observations(session, defect.id) == 0:
        defect.status = "rejected"
    return defect.status


@router.post("/review/{observation_id}", dependencies=[Depends(require_api_key)])
def submit_review_decision(
    observation_id: str,
    decision: ReviewDecision,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    force: Annotated[bool, Query()] = False,
) -> dict[str, str | None]:
    """Record a reviewer decision (accept/reject/relabel) with audit log and defect sync."""
    uid = parse_uuid_or_404(observation_id, "observation_id")
    obs = session.get(ObservationORM, uid)
    if obs is None:
        raise ApiError(404, "NOT_FOUND", f"Observation not found: {observation_id}")

    if obs.review_status in _TERMINAL_REVIEW_STATES and not force:
        raise ApiError(
            409,
            "ALREADY_REVIEWED",
            f"Observation {observation_id} already reviewed ({obs.review_status}). "
            "Pass ?force=true to override.",
        )

    old_cls = obs.cls
    new_cls_val = _apply_observation_decision(obs, decision, settings)
    session.add(
        ReviewORM(
            observation_id=obs.id,
            action=decision.action,
            old_cls=old_cls,
            new_cls=new_cls_val,
            reviewer=decision.reviewer,
            comment=decision.comment,
        )
    )
    session.flush()
    defect_status = _sync_defect_after_review(session, obs, decision, new_cls_val)
    session.commit()
    return {
        "observation_id": str(obs.id),
        "review_status": obs.review_status,
        "defect_status": defect_status,
    }
