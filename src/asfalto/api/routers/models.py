"""Loaded ONNX model metadata endpoint (`/v1/models`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from asfalto.api.deps import get_pipeline
from asfalto.inference.pipeline import InferencePipeline
from asfalto.schemas.model_card import ModelCard

router = APIRouter(prefix="/v1", tags=["models"])


@router.get("/models", response_model=list[ModelCard])
def list_models(
    pipeline: Annotated[InferencePipeline, Depends(get_pipeline)],
) -> list[ModelCard]:
    """Return ModelCard metadata for all currently loaded inference models."""
    return pipeline.loaded_cards
