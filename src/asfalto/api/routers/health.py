"""Liveness (`/health`) and readiness (`/ready`) endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from asfalto.db.session import get_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe (always 200)."""
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request) -> JSONResponse:
    """Readiness probe checking DB connectivity and loaded ONNX models."""
    db_ok = False
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except SQLAlchemyError:
        db_ok = False

    pipeline = getattr(request.app.state, "pipeline", None)
    models_ok = pipeline is not None
    models_info: dict[str, str] = pipeline.model_versions if pipeline is not None else {}

    payload: dict[str, Any] = {
        "status": "ready" if (db_ok and models_ok) else "not_ready",
        "db": db_ok,
        "models": models_info,
    }
    return JSONResponse(status_code=200 if (db_ok and models_ok) else 503, content=payload)
