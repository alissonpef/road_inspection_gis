"""Integration tests for privacy modes (roi_crop and egoblur, RNF-09 / RNF-10 / A2.7)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.db.session import get_engine
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline

pytestmark = pytest.mark.integration


def test_egoblur_mode_sets_privacy_blurred_true(
    tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """With PRIVACY_MODE=egoblur, persisted frames must record privacy_blurred=true (RNF-10)."""
    settings = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        FRAMES_DIR=tmp_path / "frames_egoblur",
        CONFIGS_DIR=configs_dir,
        PRIVACY_MODE="egoblur",
        API_KEY="",
    )
    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(configs_dir=configs_dir, ort_threads=2, skip_unusable=True),
    )
    app = create_app(settings=settings, pipeline_override=pipeline)
    app.dependency_overrides[get_settings] = lambda: settings

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE reviews, observations, defects, road_segments, "
                "frames, inspections, jobs RESTART IDENTITY CASCADE"
            )
        )

    with TestClient(app) as client:
        insp = client.post("/v1/inspections", json={"name": "privacy-test", "source": "smartphone"})
        assert insp.status_code == 201
        insp_id = insp.json()["id"]

        raw = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
        up = client.post(
            f"/v1/inspections/{insp_id}/frames",
            files={"image": ("p1.jpg", raw, "image/jpeg")},
        )
        assert up.status_code == 201
        frame_id = up.json()["frame_id"]

    with get_engine().connect() as conn:
        row = (
            conn.execute(
                text("SELECT privacy_mode, privacy_blurred FROM frames WHERE id = :fid"),
                {"fid": frame_id},
            )
            .mappings()
            .one()
        )
    assert row["privacy_mode"] == "egoblur"
    assert row["privacy_blurred"] is True
