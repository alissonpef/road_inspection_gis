"""Integration tests for HITL review/export, video+GPX async ingest, OSM segments, and API key."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.db.session import get_engine, make_session_factory
from asfalto.geo.osm_import import import_geojson_segments
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline
from asfalto.mlops.select_champion import CandidateModel, choose_champion

pytestmark = pytest.mark.integration


@pytest.fixture()
def secured_client(tmp_path: Path, fixtures_dir: Path, configs_dir: Path) -> Any:
    settings = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        FRAMES_DIR=tmp_path / "frames",
        CONFIGS_DIR=configs_dir,
        PRIVACY_MODE="roi_crop",
        API_KEY="secret-test-key",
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

    with TestClient(app) as tc:
        yield tc


def test_hitl_review_queue_relabel_409_and_training_export(
    secured_client: TestClient, fixtures_dir: Path
) -> None:
    """Exercise A2.3 + RNF-15: API key guard, review queue ordering, relabel, 409, and COCO ZIP."""
    headers = {"X-API-Key": "secret-test-key"}

    # Missing API key on write route returns 401 (RNF-15)
    assert (
        secured_client.post(
            "/v1/inspections", json={"name": "no-key", "source": "smartphone"}
        ).status_code
        == 401
    )

    insp = secured_client.post(
        "/v1/inspections", json={"name": "hitl-test", "source": "smartphone"}, headers=headers
    )
    assert insp.status_code == 201
    insp_id = insp.json()["id"]

    raw = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    r_up = secured_client.post(
        f"/v1/inspections/{insp_id}/frames",
        files={"image": ("p1.jpg", raw, "image/jpeg")},
        headers=headers,
    )
    assert r_up.status_code == 201
    assert (
        secured_client.post(f"/v1/inspections/{insp_id}/finalize", headers=headers).status_code
        == 200
    )

    queue = secured_client.get("/v1/review/queue?limit=10", headers=headers).json()
    assert len(queue) == 2
    # Score 0.52 (inside [0.25, 0.60]) must come before score 0.78
    assert queue[0]["score"] < queue[1]["score"]
    obs_id = queue[0]["observation_id"]

    # Relabel -> status 'relabeled' and defect confirmed
    r_rev = secured_client.post(
        f"/v1/review/{obs_id}",
        json={"action": "relabel", "new_cls": "pothole", "reviewer": "qa"},
        headers=headers,
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["review_status"] == "relabeled"
    assert r_rev.json()["defect_status"] == "confirmed"

    # Re-review without force -> 409 ALREADY_REVIEWED
    r_dup = secured_client.post(
        f"/v1/review/{obs_id}",
        json={"action": "accept", "reviewer": "qa"},
        headers=headers,
    )
    assert r_dup.status_code == 409

    # Export COCO ZIP includes annotations.json and cropped image
    r_zip = secured_client.get("/v1/export/training?format=coco", headers=headers)
    assert r_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
        names = zf.namelist()
        assert "annotations.json" in names
        coco = json.loads(zf.read("annotations.json"))
        assert len(coco["annotations"]) == 1
        assert len(coco["images"]) == 1


def test_video_and_gpx_ingest_job_done(
    secured_client: TestClient, fixtures_dir: Path, repo_root: Path
) -> None:
    """Exercise A2.4 + RF-23: upload GPX (30 pts) + video MP4 -> job completes -> OSM segments."""
    headers = {"X-API-Key": "secret-test-key"}
    insp = secured_client.post(
        "/v1/inspections", json={"name": "video-ci", "source": "dashcam"}, headers=headers
    )
    assert insp.status_code == 201
    insp_id = insp.json()["id"]

    gpx_bytes = (fixtures_dir / "gpx" / "track_small.gpx").read_bytes()
    r_trk = secured_client.post(
        f"/v1/inspections/{insp_id}/track",
        files={"gpx": ("track_small.gpx", gpx_bytes, "application/gpx+xml")},
        headers=headers,
    )
    assert r_trk.status_code == 201
    assert r_trk.json()["n_points"] == 30

    vid_bytes = (fixtures_dir / "video" / "drive_10s.mp4").read_bytes()
    r_vid = secured_client.post(
        f"/v1/inspections/{insp_id}/video",
        data={"sample_every_m": "5"},
        files={"video": ("drive_10s.mp4", vid_bytes, "video/mp4")},
        headers=headers,
    )
    assert r_vid.status_code == 202
    job_id = r_vid.json()["id"]

    # TestClient executes FastAPI BackgroundTasks synchronously before returning
    r_job = secured_client.get(f"/v1/jobs/{job_id}")
    assert r_job.status_code == 200
    assert r_job.json()["status"] == "done"
    assert r_job.json()["progress"] == 1.0

    # Import persistent OSM segments and confirm insertion
    with make_session_factory()() as session:
        n_segs = import_geojson_segments(
            session, repo_root / "configs" / "demo" / "route_demo.geojson", source="osm"
        )
    assert n_segs >= 10


def test_champion_selection_respects_license_and_latency() -> None:
    """Champion rule picks highest metric among allowed licenses with p95_ms <= 2000."""
    cands = [
        CandidateModel(version="1", license="AGPL-3.0", score=0.72, p95_ms=500.0),
        CandidateModel(version="2", license="Apache-2.0", score=0.60, p95_ms=2500.0),
        CandidateModel(version="3", license="Apache-2.0", score=0.55, p95_ms=1100.0),
        CandidateModel(version="4", license="Apache-2.0", score=0.55, p95_ms=900.0),
    ]
    winner = choose_champion(
        cands,
        allowed_licenses={"Apache-2.0", "MIT", "BSD-3-Clause"},
        max_p95_ms=2000.0,
    )
    assert winner.version == "4"
