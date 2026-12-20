"""Stateless prediction endpoints (`/v1/predict`, `/v1/predict/overlay`, `/v1/predict/variants`)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import cv2
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response

from asfalto.api.deps import get_pipeline, read_and_validate_image
from asfalto.api.errors import ApiError
from asfalto.api.responses import run_timed_prediction
from asfalto.config import Settings, get_settings
from asfalto.inference.overlay import render_overlay
from asfalto.inference.pipeline import InferencePipeline, OnnxDetector
from asfalto.inference.session import OrtSessionConfig, create_ort_session, load_model_card
from asfalto.schemas.inference import PredictResponse

router = APIRouter(prefix="/v1", tags=["predict"])
_VARIANT_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


def _variants_detectors_dir(settings: Settings) -> Path:
    return settings.models_variants_dir / "detectors"


def _list_detector_variants(settings: Settings) -> list[dict[str, str]]:
    base = _variants_detectors_dir(settings)
    if not base.exists():
        return []
    items: list[dict[str, str]] = []
    for entry in sorted(p for p in base.iterdir() if p.is_dir()):
        card_path = entry / "model_card.json"
        onnx_path = entry / "model.onnx"
        if not (card_path.exists() and onnx_path.exists()):
            continue
        card = load_model_card(card_path)
        items.append({"id": entry.name, "family": card.family, "license": card.license})
    return items


def _resolve_variant_dir(base_dir: Path, detector_id: str) -> Path:
    if not _VARIANT_ID_RE.match(detector_id):
        raise ApiError(400, "INVALID_VARIANT", f"Invalid detector variant id: {detector_id}")
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / detector_id).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise ApiError(400, "INVALID_VARIANT", f"Invalid detector variant id: {detector_id}")
    return candidate


def _resolve_pipeline(
    request: Request,
    base: InferencePipeline,
    settings: Settings,
    detector_id: str | None,
) -> InferencePipeline:
    if not detector_id:
        return base

    cache: dict[str, OnnxDetector] = getattr(request.app.state, "variant_cache", {})
    request.app.state.variant_cache = cache

    if detector_id not in cache:
        directory = _resolve_variant_dir(_variants_detectors_dir(settings), detector_id)
        onnx_path = directory / "model.onnx"
        card_path = directory / "model_card.json"
        if not (onnx_path.is_file() and card_path.is_file()):
            raise ApiError(404, "VARIANT_NOT_FOUND", f"Detector variant not found: {detector_id}")
        card = load_model_card(card_path)
        session = create_ort_session(
            onnx_path,
            card,
            OrtSessionConfig(
                allowed_licenses=settings.allowed_licenses_set,
                allow_agpl=settings.allow_agpl,
                ort_threads=settings.ort_threads,
            ),
        )
        cache[detector_id] = OnnxDetector(session, card)

    return InferencePipeline(
        detector=cache[detector_id],
        class_map=base.class_map,
        quality_config=base.quality_config,
        severity_config=base.severity_config,
        skip_unusable=base.skip_unusable,
    )


class _PredictParams:
    def __init__(
        self,
        image: Annotated[UploadFile, File(...)],
        score_threshold: Annotated[float | None, Query(ge=0.0, le=1.0)] = None,
        detector: Annotated[str | None, Query()] = None,
    ) -> None:
        self.image = image
        self.score_threshold = score_threshold
        self.detector = detector


@router.get("/predict/variants")
def list_predict_variants(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, list[dict[str, str]]]:
    """List available local detector variants for interactive comparison."""
    return {"detectors": _list_detector_variants(settings)}


@router.post("/predict", response_model=PredictResponse)
def predict_image(
    request: Request,
    pipeline: Annotated[InferencePipeline, Depends(get_pipeline)],
    settings: Annotated[Settings, Depends(get_settings)],
    params: Annotated[_PredictParams, Depends()],
) -> PredictResponse:
    """Run stateless quality checks and bounding-box detection on one image."""
    _raw, bgr = read_and_validate_image(params.image, settings)
    active = _resolve_pipeline(request, pipeline, settings, params.detector)
    return run_timed_prediction(active, bgr, score_threshold=params.score_threshold)


@router.post("/predict/overlay")
def predict_overlay(
    request: Request,
    pipeline: Annotated[InferencePipeline, Depends(get_pipeline)],
    settings: Annotated[Settings, Depends(get_settings)],
    params: Annotated[_PredictParams, Depends()],
) -> Response:
    """Run stateless inference and return a PNG with labeled bounding boxes."""
    _raw, bgr = read_and_validate_image(params.image, settings)
    active = _resolve_pipeline(request, pipeline, settings, params.detector)
    resp = run_timed_prediction(active, bgr, score_threshold=params.score_threshold)
    overlay = render_overlay(bgr, resp.detections)
    ok, encoded = cv2.imencode(".png", overlay)
    if not ok:
        raise ApiError(500, "ENCODE_FAILED", "Failed to encode overlay PNG.")
    return Response(content=encoded.tobytes(), media_type="image/png")
