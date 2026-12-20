"""Offline unit tests for FastAPI routers, dependencies, errors, and GeoJSON helpers."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import cv2
import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from asfalto.api import deps
from asfalto.api.errors import ApiError
from asfalto.api.responses import remap_roi_y, stream_upload_to_file
from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.db.models import InspectionORM
from asfalto.db.session import get_session
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline


class _FakeExecuteResult:
    def __init__(self, scalar_val: Any = None, rows: list[Any] | None = None) -> None:
        self._scalar = scalar_val
        self._rows = rows or []

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return 0 if self._scalar is None else self._scalar

    def scalars(self) -> list[Any]:
        return self._rows


class _FakeSession:
    def __init__(self) -> None:
        self.store: dict[tuple[type[Any], uuid.UUID], Any] = {}
        self.added: list[Any] = []
        self.scalar_results: list[Any] = []
        self.rows_results: list[list[Any]] = []
        self.committed = False

    def seed(self, model_cls: type[Any], obj_id: uuid.UUID, obj: Any) -> None:
        self.store[(model_cls, obj_id)] = obj

    def get(self, model_cls: type[Any], key: uuid.UUID) -> Any:
        return self.store.get((model_cls, key))

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        self.added.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        for obj in objs:
            self.add(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.committed = True

    def refresh(self, _obj: Any) -> None:
        return None

    def execute(self, _stmt: Any, _params: Any = None) -> _FakeExecuteResult:
        scalar = self.scalar_results.pop(0) if self.scalar_results else None
        rows = self.rows_results.pop(0) if self.rows_results else []
        return _FakeExecuteResult(scalar_val=scalar, rows=rows)


def _build_test_client(
    tmp_path: Path,
    fixtures_dir: Path,
    configs_dir: Path,
    *,
    api_key: str = "secret",
    fake_session: _FakeSession | None = None,
) -> tuple[TestClient, Settings, _FakeSession]:
    sess = fake_session or _FakeSession()
    variants_dir = tmp_path / "variants"
    det_dir = variants_dir / "detectors" / "dummy-v1"
    det_dir.mkdir(parents=True, exist_ok=True)
    (det_dir / "model.onnx").write_bytes(
        (fixtures_dir / "onnx" / "dummy_detector.onnx").read_bytes()
    )
    (det_dir / "model_card.json").write_bytes(
        (fixtures_dir / "onnx" / "model_card.json").read_bytes()
    )

    cfg = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        MODELS_VARIANTS_DIR=variants_dir,
        FRAMES_DIR=tmp_path / "frames",
        CONFIGS_DIR=configs_dir,
        PRIVACY_MODE="roi_crop",
        API_KEY=api_key,
        CORS_ORIGINS="http://localhost:3000",
    )
    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(ort_threads=1, skip_unusable=True, configs_dir=configs_dir),
    )
    app = create_app(settings=cfg, pipeline_override=pipeline)
    app.state.pipeline = pipeline
    app.state.variant_cache = {}

    def _override_session() -> _FakeSession:
        return sess

    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_session] = _override_session
    return TestClient(app), cfg, sess


def test_health_metrics_and_variants(tmp_path: Path, fixtures_dir: Path, configs_dir: Path) -> None:
    """Health, metrics, models, predict variants, and API key guard work offline."""
    client, _cfg, _sess = _build_test_client(tmp_path, fixtures_dir, configs_dir)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/metrics").status_code == 200
    assert client.get("/v1/models").status_code == 200

    r_vars = client.get("/v1/predict/variants")
    assert r_vars.status_code == 200
    assert r_vars.json()["detectors"][0]["id"] == "dummy-v1"

    img = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    r_pred = client.post(
        "/v1/predict?detector=dummy-v1&score_threshold=0.1",
        files={"image": ("road.jpg", img, "image/jpeg")},
    )
    assert r_pred.status_code == 200
    assert (
        client.post("/v1/predict?detector=../bad", files={"image": ("a.jpg", img)}).status_code
        == 400
    )
    assert (
        client.post("/v1/predict?detector=missing", files={"image": ("a.jpg", img)}).status_code
        == 404
    )

    r_unauth = client.post("/v1/inspections", json={"name": "run", "source": "smartphone"})
    assert r_unauth.status_code == 401
    r_ov = client.post("/v1/predict/overlay", files={"image": ("road.jpg", img, "image/jpeg")})
    assert r_ov.status_code == 200


def test_deps_errors_and_stream_helpers(
    tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Upload validation, bbox, ROI remap, streaming upload, and error handlers reject bad data."""
    assert remap_roi_y(0.6, 0.9) == pytest.approx((0.2, 0.8))
    assert remap_roi_y(0.1, 0.4) is None
    assert deps.parse_bbox_param("-47,-24,-46,-23") == (-47.0, -24.0, -46.0, -23.0)

    for bad_bbox in ("1,2,3", "a,b,c,d", "-200,0,10,10", "10,10,10,20"):
        with pytest.raises(ApiError):
            deps.parse_bbox_param(bad_bbox)

    fake_upload = cast(Any, SimpleNamespace(file=io.BytesIO(b"abc"), content_type="image/jpeg"))
    with pytest.raises(ApiError) as exc_info:
        stream_upload_to_file(fake_upload, tmp_path / "big.bin", max_bytes=2)
    assert exc_info.value.code == "PAYLOAD_TOO_LARGE"

    empty_upload = cast(Any, SimpleNamespace(file=io.BytesIO(b""), content_type="image/jpeg"))
    with pytest.raises(ApiError) as exc_empty:
        stream_upload_to_file(empty_upload, tmp_path / "empty.bin", max_bytes=1024)
    assert exc_empty.value.code == "EMPTY_FILE"

    bad_mime = cast(Any, SimpleNamespace(file=io.BytesIO(b"abc"), content_type="text/plain"))
    cfg = Settings(CONFIGS_DIR=configs_dir, FRAMES_DIR=tmp_path)
    with pytest.raises(ApiError) as exc_mime:
        deps.read_and_validate_image(bad_mime, cfg)
    assert exc_mime.value.code == "UNSUPPORTED_MEDIA_TYPE"


def test_error_handlers_and_ready_states(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """`/ready` handles DB failures; HTTPException & validation errors return structured JSON."""
    client, _cfg, _sess = _build_test_client(tmp_path, fixtures_dir, configs_dir, api_key="")

    class _BadEngine:
        def connect(self) -> Any:
            raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr("asfalto.api.routers.health.get_engine", _BadEngine)
    assert client.get("/ready").status_code == 503

    app_obj = cast(Any, client.app)

    @app_obj.get("/_test_http_exc")
    def _raise_http() -> None:
        raise HTTPException(status_code=403, detail="denied")

    resp = client.get("/_test_http_exc")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


def test_defects_segments_and_export_endpoints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Defects, segments, GeoJSON export, and HITL COCO ZIP export endpoints serialize."""
    sess = _FakeSession()
    client, _cfg, _ = _build_test_client(
        tmp_path, fixtures_dir, configs_dir, api_key="", fake_session=sess
    )
    insp_id = uuid.uuid4()
    def_id = uuid.uuid4()
    frame_id = uuid.uuid4()
    obs_id = uuid.uuid4()

    sess.seed(
        InspectionORM,
        insp_id,
        SimpleNamespace(id=insp_id, name="run", source="smartphone", status="done"),
    )
    frame_img = tmp_path / "frames" / "f.jpg"
    frame_img.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(frame_img), np.full((64, 64, 3), 128, dtype=np.uint8))

    defect_row = {
        "id": def_id,
        "cls": "pothole",
        "super_cls": "pothole",
        "status": "open",
        "max_severity": "high",
        "max_score": 0.91,
        "n_observations": 2,
        "first_seen_at": datetime.now(UTC),
        "last_seen_at": datetime.now(UTC),
        "geo_source": "exif",
        "is_synthetic": False,
        "segment_id": None,
        "best_frame_id": frame_id,
        "geometry": {"type": "Point", "coordinates": [-46.65, -23.56]},
    }
    seg_row = {
        "id": uuid.uuid4(),
        "inspection_id": insp_id,
        "source": "osm",
        "seq": 0,
        "length_m": 50.0,
        "isp": 82.0,
        "isp_class": "good",
        "n_defects": 1,
        "geometry": {"type": "LineString", "coordinates": [[-46.65, -23.56], [-46.651, -23.561]]},
    }

    monkeypatch.setattr(
        "asfalto.api.routers.defects.query_defects_bbox", lambda _s, _f: [defect_row]
    )
    monkeypatch.setattr(
        "asfalto.api.routers.defects.get_defect_detail",
        lambda _s, uid: (
            None
            if uid != def_id
            else {
                **defect_row,
                "observations": [
                    {
                        "id": obs_id,
                        "frame_id": frame_id,
                        "inspection_id": insp_id,
                        "cls": "pothole",
                        "super_cls": "pothole",
                        "score": 0.91,
                        "x1": 0.1,
                        "y1": 0.6,
                        "x2": 0.3,
                        "y2": 0.8,
                        "severity": "high",
                        "review_status": "accepted",
                        "captured_at": datetime.now(UTC),
                        "geo_source": "exif",
                        "attribution": None,
                    }
                ],
            }
        ),
    )
    monkeypatch.setattr(
        "asfalto.api.routers.segments.query_segments_bbox", lambda *_a, **_k: [seg_row]
    )
    monkeypatch.setattr(
        "asfalto.api.routers.export.export_inspection_features",
        lambda _s, _u: ([defect_row], [seg_row], ["OSM"]),
    )
    monkeypatch.setattr(
        "asfalto.api.routers.export.list_reviewed_observations",
        lambda _s, since=None: [
            {
                "id": obs_id,
                "frame_id": frame_id,
                "cls": "pothole",
                "x1": 0.1,
                "y1": 0.6,
                "x2": 0.3,
                "y2": 0.8,
                "width": 64,
                "height": 64,
                "image_uri": frame_img.as_uri(),
                "privacy_mode": "roi_crop",
                "attribution": None,
            }
        ],
    )

    assert client.get("/v1/defects?bbox=-47,-24,-46,-23").status_code == 200
    assert client.get(f"/v1/defects/{def_id}").status_code == 200
    assert client.get(f"/v1/defects/{uuid.uuid4()}").status_code == 404
    assert client.get("/v1/segments?bbox=-47,-24,-46,-23").status_code == 200
    assert client.get("/v1/segments?bbox=-47,-24,-46,-23&inspection_id=bad").status_code == 422
    assert client.get(f"/v1/export/geojson?inspection_id={insp_id}").status_code == 200

    r_zip = client.get("/v1/export/training")
    assert r_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
        coco = json.loads(zf.read("annotations.json"))
        assert len(coco["annotations"]) == 1
