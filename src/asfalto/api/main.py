"""FastAPI application entry point and model-loading lifespan."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from asfalto.api.errors import install_error_handlers
from asfalto.api.logging import configure_json_logging, log_http_request
from asfalto.api.metrics import metrics_response
from asfalto.api.routers import (
    defects,
    export,
    health,
    inspections,
    jobs,
    models,
    predict,
    review,
    segments,
)
from asfalto.config import Settings, get_settings
from asfalto.data.classmap import load_class_map
from asfalto.inference.pipeline import (
    InferencePipeline,
    LocalPipelineOptions,
    OnnxDetector,
    load_local_pipeline,
    load_severity_config,
)
from asfalto.inference.session import OrtSessionConfig, create_ort_session
from asfalto.mlops.registry import download_registered_model
from asfalto.quality.blur import load_quality_config

logger = logging.getLogger(__name__)


def _load_pipeline_from_settings(settings: Settings) -> InferencePipeline:
    """Load the ONNX detector from local directory or MLflow Registry."""
    if settings.model_source == "mlflow":
        det_onnx, _det_card_path, det_card = download_registered_model(
            "asfalto-detector",
            alias="champion",
            cache_dir=settings.models_cache_dir,
            tracking_uri=settings.mlflow_tracking_uri,
        )
        det_session = create_ort_session(
            det_onnx,
            det_card,
            OrtSessionConfig(
                allowed_licenses=settings.allowed_licenses_set,
                allow_agpl=settings.allow_agpl,
                ort_threads=settings.ort_threads,
            ),
        )
        detector = OnnxDetector(det_session, det_card)
        return InferencePipeline(
            detector=detector,
            class_map=load_class_map(settings.configs_dir / "classes.yaml"),
            quality_config=load_quality_config(settings.configs_dir / "quality.yaml"),
            severity_config=load_severity_config(settings.configs_dir / "severity.yaml"),
            skip_unusable=settings.skip_unusable,
        )

    return load_local_pipeline(
        settings.models_dir,
        LocalPipelineOptions(
            allowed_licenses=settings.allowed_licenses_set,
            allow_agpl=settings.allow_agpl,
            ort_threads=settings.ort_threads,
            skip_unusable=settings.skip_unusable,
            configs_dir=settings.configs_dir,
        ),
    )


def _register_routers(app: FastAPI) -> None:
    for mod in (health, models, predict, inspections, defects, segments, export, review, jobs):
        app.include_router(mod.router)
    app.add_api_route("/metrics", metrics_response, methods=["GET"], tags=["observability"])


def create_app(
    *,
    settings: Settings | None = None,
    pipeline_override: InferencePipeline | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_json_logging()
        app.state.variant_cache = {}
        if pipeline_override is not None:
            app.state.pipeline = pipeline_override
        else:
            try:
                app.state.pipeline = _load_pipeline_from_settings(cfg)
            except (FileNotFoundError, OSError, RuntimeError, ValueError):
                logger.exception("Failed to load inference models at startup")
                app.state.pipeline = None
        yield

    app = FastAPI(
        title="Asfalto Road Inspection API",
        version="0.1.0",
        description="Georeferenced road damage detection and ISP mapping API.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(log_http_request)
    install_error_handlers(app)
    _register_routers(app)
    return app


app = create_app()
