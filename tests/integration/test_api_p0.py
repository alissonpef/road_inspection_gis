"""Integration tests for FastAPI P0 endpoints, georeferencing, GeoJSON, and historical merge."""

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
def client(tmp_path: Path, fixtures_dir: Path, configs_dir: Path) -> Any:
    """Create a TestClient backed by PostGIS (compose/CI) and local dummy ONNX fixtures."""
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
        LocalPipelineOptions(ort_threads=2, skip_unusable=True, configs_dir=configs_dir),
    )
    app = create_app(settings=settings, pipeline_override=pipeline)
    app.dependency_overrides[get_settings] = lambda: settings

    # Clean tables before each integration test so results are deterministic
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE reviews, observations, defects, road_segments, "
                "frames, inspections, jobs RESTART IDENTITY CASCADE"
            )
        )

    with TestClient(app) as tc:
        yield tc


def test_api_health(client: TestClient) -> None:
    """GET /health returns ok, /ready returns ready with db + models, /v1/models lists cards."""
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}

    r_ready = client.get("/ready")
    assert r_ready.status_code == 200
    body = r_ready.json()
    assert body["status"] == "ready"
    assert body["db"] is True
    assert "detector" in body["models"]

    r_models = client.get("/v1/models")
    assert r_models.status_code == 200
    assert len(r_models.json()) == 1


def test_api_predict_dummy_model(client: TestClient, fixtures_dir: Path) -> None:
    """POST /v1/predict works for sharp + blurry fixtures; /v1/predict/overlay returns image/png."""
    sharp_bytes = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    r = client.post("/v1/predict", files={"image": ("sharp.jpg", sharp_bytes, "image/jpeg")})
    assert r.status_code == 200
    data = r.json()
    assert data["quality"]["is_usable"] is True
    assert len(data["detections"]) == 2
    assert data["timings_ms"]["total"] > 0

    blur_bytes = (fixtures_dir / "images" / "synthetic_blur_01.jpg").read_bytes()
    r_blur = client.post("/v1/predict", files={"image": ("blur.jpg", blur_bytes, "image/jpeg")})
    assert r_blur.status_code == 200
    bdata = r_blur.json()
    assert bdata["quality"]["is_usable"] is False
    assert "blurry" in bdata["quality"]["reasons"]
    assert bdata["detections"] == []

    r_ov = client.post(
        "/v1/predict/overlay", files={"image": ("sharp.jpg", sharp_bytes, "image/jpeg")}
    )
    assert r_ov.status_code == 200
    assert r_ov.headers["content-type"].startswith("image/png")
    assert r_ov.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_api_frames_requires_georeference_422(client: TestClient, fixtures_dir: Path) -> None:
    """Uploading an image without EXIF GPS and without lat/lon fails with 422 NO_GEOREFERENCE."""
    insp = client.post("/v1/inspections", json={"name": "geo-check", "source": "smartphone"})
    assert insp.status_code == 201
    insp_id = insp.json()["id"]

    # Image without EXIF and without lat/lon -> 422 NO_GEOREFERENCE
    no_exif = (fixtures_dir / "images" / "synthetic_clean_01.jpg").read_bytes()
    r_fail = client.post(
        f"/v1/inspections/{insp_id}/frames",
        files={"image": ("clean.jpg", no_exif, "image/jpeg")},
    )
    assert r_fail.status_code == 422
    assert r_fail.json()["code"] == "NO_GEOREFERENCE"

    # Image with EXIF GPS succeeds automatically with geo_source='exif'
    with_exif = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    r_ok = client.post(
        f"/v1/inspections/{insp_id}/frames",
        files={"image": ("exif.jpg", with_exif, "image/jpeg")},
    )
    assert r_ok.status_code == 201
    assert r_ok.json()["geo_source"] == "exif"

    # Invalid inspection source returns 422
    r_bad_insp = client.post("/v1/inspections", json={"name": "x", "source": "drone"})
    assert r_bad_insp.status_code == 422


def _upload_synthetic_frames(client: TestClient, fixtures_dir: Path, insp_id: str) -> str:
    imgs = [
        ("synthetic_pothole_01.jpg", -23.5614, -46.6565),
        ("synthetic_pothole_02.jpg", -23.5619, -46.6560),
        ("synthetic_pothole_03.jpg", -23.5624, -46.6555),
    ]
    frame_id = ""
    for idx, (fname, lat, lon) in enumerate(imgs):
        raw = (fixtures_dir / "images" / fname).read_bytes()
        r = client.post(
            f"/v1/inspections/{insp_id}/frames",
            data={
                "lat": str(lat),
                "lon": str(lon),
                "geo_source": "synthetic",
                "captured_at": datetime(2026, 12, 13, 12, 0, idx * 5, tzinfo=UTC).isoformat(),
            },
            files={"image": (fname, raw, "image/jpeg")},
        )
        assert r.status_code == 201
        frame_id = r.json()["frame_id"]
    return frame_id


def _assert_export_and_frame(client: TestClient, insp_id: str, frame_id: str) -> None:
    r_seg = client.get(f"/v1/segments?bbox=-180,-90,180,90&inspection_id={insp_id}")
    assert r_seg.status_code == 200
    segs = r_seg.json()["features"]
    assert len(segs) >= 1
    assert all(0.0 <= s["properties"]["isp"] <= 100.0 for s in segs)

    r_exp = client.get(f"/v1/export/geojson?inspection_id={insp_id}")
    assert r_exp.status_code == 200
    assert "attachment" in r_exp.headers["content-disposition"]

    r_img = client.get(f"/v1/frames/{frame_id}/image?overlay=true")
    assert r_img.status_code == 200
    assert r_img.headers["content-type"].startswith("image/jpeg")


def test_api_defects_geojson_rfc7946(client: TestClient, fixtures_dir: Path) -> None:
    """End-to-end inspection -> finalize -> RFC 7946 defects, segments, export, and frame image."""
    insp = client.post("/v1/inspections", json={"name": "sp-run", "source": "dataset"})
    assert insp.status_code == 201
    insp_id = insp.json()["id"]

    frame_id = _upload_synthetic_frames(client, fixtures_dir, insp_id)
    r_fin = client.post(f"/v1/inspections/{insp_id}/finalize")
    assert r_fin.status_code == 200
    assert r_fin.json()["status"] == "done"

    assert client.get("/v1/defects").status_code == 422
    assert len(client.get("/v1/defects?bbox=-180,-90,180,90").json()["features"]) == 0

    r_def = client.get("/v1/defects?bbox=-180,-90,180,90&include_synthetic=true")
    assert r_def.status_code == 200
    assert r_def.headers["content-type"].startswith("application/geo+json")
    fc = r_def.json()
    assert fc["type"] == "FeatureCollection"
    assert fc["metadata"]["crs"] == "EPSG:4326"
    feat0 = fc["features"][0]
    assert feat0["geometry"]["type"] == "Point"
    assert len(feat0["geometry"]["coordinates"]) == 2
    assert feat0["properties"]["kind"] == "defect"

    r_one = client.get(f"/v1/defects/{feat0['id']}")
    assert r_one.status_code == 200
    assert len(r_one.json()["properties"]["observations"]) >= 1

    _assert_export_and_frame(client, insp_id, frame_id)


def test_merge_history_within_5m(client: TestClient, fixtures_dir: Path) -> None:
    """Two inspections observing the same location within 5 m merge into 1 defect (n_obs == 2)."""
    img1 = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    img2 = (fixtures_dir / "images" / "synthetic_pothole_02.jpg").read_bytes()

    for idx, (img_bytes, lat) in enumerate([(img1, -23.56140), (img2, -23.56142)]):
        insp = client.post("/v1/inspections", json={"name": f"pass-{idx}", "source": "smartphone"})
        insp_id = insp.json()["id"]
        r_up = client.post(
            f"/v1/inspections/{insp_id}/frames",
            data={
                "lat": str(lat),
                "lon": "-46.65650",
                "geo_source": "manual",
                "captured_at": datetime(2026, 12, 13 + idx, 10, 0, 0, tzinfo=UTC).isoformat(),
            },
            files={"image": (f"p{idx}.jpg", img_bytes, "image/jpeg")},
        )
        assert r_up.status_code == 201
        r_fin = client.post(f"/v1/inspections/{insp_id}/finalize")
        assert r_fin.status_code == 200

    r_def = client.get("/v1/defects?bbox=-47,-24,-46,-23")
    assert r_def.status_code == 200
    feats = r_def.json()["features"]
    # Dummy detector emits 1 pothole + 1 crack per frame -> both merge across the 2 passes
    assert len(feats) == 2
    assert all(f["properties"]["n_observations"] == 2 for f in feats)
