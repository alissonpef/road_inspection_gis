"""Database operations for inspections, frames, and model version rows."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from asfalto.db.models import FrameORM, InspectionORM, ModelVersionORM, ObservationORM
from asfalto.schemas.inspection import InspectionCreate
from asfalto.schemas.model_card import ModelCard

_SHA256_LEN = 64


def ensure_model_version(
    session: Session,
    card: ModelCard,
    *,
    mlflow_uri: str | None = None,
) -> ModelVersionORM:
    """Idempotently upsert a `model_versions` row for a loaded `ModelCard`."""
    stmt = select(ModelVersionORM).where(
        ModelVersionORM.name == card.name,
        ModelVersionORM.version == card.version,
    )
    existing = session.execute(stmt).scalar_one_or_none()
    if existing is not None:
        return existing

    row = ModelVersionORM(
        name=card.name,
        task=card.task,
        version=card.version,
        family=card.family,
        license=card.license,
        mlflow_uri=mlflow_uri,
        onnx_sha256=(card.onnx_sha256 or "0" * _SHA256_LEN)[:_SHA256_LEN].ljust(_SHA256_LEN, "0"),
        card=card.model_dump(mode="json"),
    )
    session.add(row)
    session.flush()
    return row


def create_inspection(session: Session, payload: InspectionCreate) -> InspectionORM:
    """Create a new inspection row."""
    row = InspectionORM(
        name=payload.name,
        source=payload.source,
        status="open",
        started_at=payload.started_at,
        notes=payload.notes,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def get_inspection_with_counts(
    session: Session,
    inspection_id: uuid.UUID,
) -> tuple[InspectionORM, int, int] | None:
    """Fetch an inspection along with `(n_frames, n_observations)` counts."""
    insp = session.get(InspectionORM, inspection_id)
    if insp is None:
        return None
    n_frames = int(
        session.execute(
            select(func.count(FrameORM.id)).where(FrameORM.inspection_id == inspection_id)
        ).scalar_one()
    )
    n_obs = int(
        session.execute(
            select(func.count(ObservationORM.id))
            .join(FrameORM, ObservationORM.frame_id == FrameORM.id)
            .where(FrameORM.inspection_id == inspection_id)
        ).scalar_one()
    )
    return insp, n_frames, n_obs


def next_frame_seq(session: Session, inspection_id: uuid.UUID) -> int:
    """Return next sequential frame index for an inspection."""
    current = session.execute(
        select(func.max(FrameORM.seq)).where(FrameORM.inspection_id == inspection_id)
    ).scalar_one()
    return 0 if current is None else int(current) + 1
