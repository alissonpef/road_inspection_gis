"""Integration tests for multi-inspection history, repaired_suspected, and rejection (A2.5)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.db.session import get_engine
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline

pytestmark = pytest.mark.integration


@pytest.fixture()
def history_client(tmp_path: Path, fixtures_dir: Path, configs_dir: Path) -> Any:
    settings = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        FRAMES_DIR=tmp_path / "frames",
        CONFIGS_DIR=configs_dir,
        PRIVACY_MODE="roi_crop",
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

    with TestClient(app) as tc:
        yield tc


def _upload_and_finalize(
    client: TestClient,
    name: str,
    frames: list[tuple[bytes, float, float, int]],
) -> str:
    insp = client.post("/v1/inspections", json={"name": name, "source": "smartphone"})
    assert insp.status_code == 201
    insp_id = str(insp.json()["id"])
    for idx, (img_bytes, lat, lon, day) in enumerate(frames):
        r = client.post(
            f"/v1/inspections/{insp_id}/frames",
            data={
                "lat": str(lat),
                "lon": str(lon),
                "geo_source": "manual",
                "captured_at": datetime(2026, 12, day, 10, 0, idx * 5, tzinfo=UTC).isoformat(),
            },
            files={"image": (f"f_{idx}.jpg", img_bytes, "image/jpeg")},
        )
        assert r.status_code == 201
    fin = client.post(f"/v1/inspections/{insp_id}/finalize")
    assert fin.status_code == 200
    return insp_id


def test_second_inspection_merges_same_defect(
    history_client: TestClient, fixtures_dir: Path
) -> None:
    """Second inspection within 5 m merges into existing defect (n_observations == 2)."""
    img1 = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    img2 = (fixtures_dir / "images" / "synthetic_pothole_02.jpg").read_bytes()

    _upload_and_finalize(history_client, "pass-1", [(img1, -23.56140, -46.65650, 10)])
    _upload_and_finalize(history_client, "pass-2", [(img2, -23.56142, -46.65650, 12)])

    feats = history_client.get("/v1/defects?bbox=-47,-24,-46,-23").json()["features"]
    assert len(feats) == 2  # pothole + crack_longitudinal from canonical fixture
    assert all(f["properties"]["n_observations"] == 2 for f in feats)


def test_repaired_suspected_after_two_misses(
    history_client: TestClient, fixtures_dir: Path
) -> None:
    """Two subsequent inspections covering the road without re-observing flag repaired_suspected."""
    sharp = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    # Blurry images are skipped by inference (0 observations), simulating a clean/repaired pass
    blur1 = (fixtures_dir / "images" / "synthetic_blur_01.jpg").read_bytes()
    blur2 = (fixtures_dir / "images" / "synthetic_blur_02.jpg").read_bytes()

    # Pass 1: observes defect at (-23.5614, -46.6565)
    _upload_and_finalize(
        history_client,
        "pass-1-observe",
        [(sharp, -23.56140, -46.65650, 10), (blur1, -23.56180, -46.65650, 10)],
    )

    # Pass 2: covers exact same corridor (within 10 m) with zero defect observations -> still open
    _upload_and_finalize(
        history_client,
        "pass-2-miss-1",
        [(blur1, -23.56135, -46.65650, 11), (blur2, -23.56150, -46.65650, 11)],
    )
    feats_after_1 = history_client.get("/v1/defects?bbox=-47,-24,-46,-23").json()["features"]
    assert all(f["properties"]["status"] == "open" for f in feats_after_1)

    # Pass 3: second consecutive covering inspection without observation -> repaired_suspected
    _upload_and_finalize(
        history_client,
        "pass-3-miss-2",
        [(blur1, -23.56135, -46.65650, 12), (blur2, -23.56150, -46.65650, 12)],
    )
    feats_after_2 = history_client.get("/v1/defects?bbox=-47,-24,-46,-23").json()["features"]
    assert len(feats_after_2) == 2
    assert all(f["properties"]["status"] == "repaired_suspected" for f in feats_after_2)


def test_rejected_defect_hidden_from_map(history_client: TestClient, fixtures_dir: Path) -> None:
    """Rejecting all observations marks defect rejected and hides it from /v1/defects."""
    sharp = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    _upload_and_finalize(history_client, "reject-pass", [(sharp, -23.56140, -46.65650, 10)])

    before = history_client.get("/v1/defects?bbox=-47,-24,-46,-23").json()["features"]
    assert len(before) == 2
    target_defect_id = before[0]["id"]

    detail = history_client.get(f"/v1/defects/{target_defect_id}").json()
    for obs in detail["properties"]["observations"]:
        r = history_client.post(
            f"/v1/review/{obs['observation_id']}",
            json={"action": "reject", "reviewer": "qa"},
        )
        assert r.status_code == 200
        assert r.json()["defect_status"] == "rejected"

    after = history_client.get("/v1/defects?bbox=-47,-24,-46,-23").json()["features"]
    assert len(after) == 1
    assert all(f["id"] != target_defect_id for f in after)
