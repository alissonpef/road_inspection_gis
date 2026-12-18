"""Application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for the asfalto service and CLI tools."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = Field(
        default="postgresql+psycopg://asfalto:asfalto@localhost:5432/asfalto",
        alias="DATABASE_URL",
    )
    mlflow_tracking_uri: str = Field(
        default="http://localhost:5000",
        alias="MLFLOW_TRACKING_URI",
    )
    model_source: Literal["local", "mlflow"] = Field(default="local", alias="MODEL_SOURCE")
    models_dir: Path = Field(default=Path("tests/fixtures/onnx"), alias="MODELS_DIR")
    models_cache_dir: Path = Field(default=Path("models/cache"), alias="MODELS_CACHE_DIR")
    models_variants_dir: Path = Field(
        default=Path("models/dgx_variants"),
        alias="MODELS_VARIANTS_DIR",
    )
    egoblur_models_dir: Path = Field(default=Path("models/egoblur"), alias="EGOBLUR_MODELS_DIR")

    api_key: str = Field(default="", alias="API_KEY")
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")
    default_api_url: str = Field(default="http://localhost:8000", alias="DEFAULT_API_URL")
    privacy_mode: Literal["none", "roi_crop", "egoblur"] = Field(
        default="roi_crop",
        alias="PRIVACY_MODE",
    )
    roi_top_ratio: float = Field(default=0.5, ge=0.0, lt=1.0, alias="ROI_TOP_RATIO")
    allowed_model_licenses: str = Field(
        default="Apache-2.0,MIT,BSD-3-Clause",
        alias="ALLOWED_MODEL_LICENSES",
    )
    allow_agpl: bool = Field(default=False, alias="ALLOW_AGPL")

    ort_threads: int = Field(default=4, ge=1, alias="ORT_THREADS")
    skip_unusable: bool = Field(default=True, alias="SKIP_UNUSABLE")
    auto_accept_threshold: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        alias="AUTO_ACCEPT_THRESHOLD",
    )
    jpeg_persist_quality: int = Field(default=88, ge=1, le=100, alias="JPEG_PERSIST_QUALITY")

    review_uncertain_min: float = Field(default=0.25, ge=0.0, le=1.0, alias="REVIEW_UNCERTAIN_MIN")
    review_uncertain_max: float = Field(default=0.60, ge=0.0, le=1.0, alias="REVIEW_UNCERTAIN_MAX")
    osm_snap_radius_m: float = Field(default=15.0, gt=0.0, alias="OSM_SNAP_RADIUS_M")
    map_attribution: str = Field(
        default="Map data (c) OpenStreetMap contributors",
        alias="MAP_ATTRIBUTION",
    )

    frames_dir: Path = Field(default=Path("data/frames"), alias="FRAMES_DIR")
    configs_dir: Path = Field(default=Path("configs"), alias="CONFIGS_DIR")
    storage_backend: Literal["local", "s3"] = Field(default="local", alias="STORAGE_BACKEND")

    max_image_upload_mb: int = Field(default=15, ge=1, alias="MAX_IMAGE_UPLOAD_MB")
    max_video_upload_mb: int = Field(default=500, ge=1, alias="MAX_VIDEO_UPLOAD_MB")
    video_fallback_fps: float = Field(default=10.0, gt=0.0, alias="VIDEO_FALLBACK_FPS")
    video_fallback_step_s: float = Field(default=0.5, gt=0.0, alias="VIDEO_FALLBACK_STEP_S")

    mapillary_api_url: str = Field(
        default="https://graph.mapillary.com/images",
        alias="MAPILLARY_API_URL",
    )
    mapillary_token: str = Field(default="", alias="MAPILLARY_TOKEN")
    vlm_provider: Literal["none", "ollama", "gemini"] = Field(default="none", alias="VLM_PROVIDER")
    vlm_send_images: bool = Field(default=False, alias="VLM_SEND_IMAGES")

    @property
    def allowed_licenses_set(self) -> set[str]:
        """Parse comma-separated allowed SPDX license identifiers."""
        return {item.strip() for item in self.allowed_model_licenses.split(",") if item.strip()}

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        items = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return items or ["*"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
