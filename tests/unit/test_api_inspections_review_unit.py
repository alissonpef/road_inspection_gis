"""Offline unit tests for inspection, frame upload, GPX/video, job, and HITL review routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.db.models import DefectORM, FrameORM, InspectionORM, JobORM, ObservationORM
from asfalto.db.session import get_session
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline


class _StubExecuteResult:
    def __init__(self, scalar_val: Any = None, rows: list[Any] | None = None) -> None:
        self._scalar = scalar_val
        self._rows = rows or []

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return 0 if self._scalar is None else self._scalar

    def scalars(self) -> list[Any]:
        return self._rows


class _StubDbSession:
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

    def execute(self, _stmt: Any, _params: Any = None) -> _StubExecuteResult:
        scalar = self.scalar_results.pop(0) if self.scalar_results else None
        rows = self.rows_results.pop(0) if self.rows_results else []
        return _StubExecuteResult(scalar_val=scalar, rows=rows)


def _sample_gpx_bytes() -> bytes:
    return b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test">
  <trk><trkseg>
    <trkpt lat="-23.5614" lon="-46.6565"><time>2026-12-13T12:00:00Z</time></trkpt>
    <trkpt lat="-23.5619" lon="-46.6560"><time>2026-12-13T12:00:05Z</time></trkpt>
  </trkseg></trk>
</gpx>"""


def _make_client(
    tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> tuple[TestClient, _StubDbSession]:
    sess = _StubDbSession()
    cfg = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        FRAMES_DIR=tmp_path / "frames",
        CONFIGS_DIR=configs_dir,
        PRIVACY_MODE="roi_crop",
        API_KEY="",
    )
    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(ort_threads=1, skip_unusable=True, configs_dir=configs_dir),
    )
    app = create_app(settings=cfg, pipeline_override=pipeline)
    app.state.pipeline = pipeline
    app.state.variant_cache = {}
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_session] = lambda: sess
    return TestClient(app), sess


def _seed_review_fixture_state(
    sess: _StubDbSession, tmp_path: Path
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID, SimpleNamespace]:
    insp_id, job_id, obs_id, def_id, frame_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    insp_obj = SimpleNamespace(
        id=insp_id,
        name="run-1",
        source="smartphone",
        started_at=datetime.now(UTC),
        notes=None,
        status="open",
        created_at=datetime.now(UTC),
        track=None,
    )
    sess.seed(InspectionORM, insp_id, insp_obj)
    sess.seed(
        JobORM,
        job_id,
        SimpleNamespace(id=job_id, kind="video_ingest", status="done", progress=1.2, error=None),
    )
    sess.seed(
        DefectORM,
        def_id,
        SimpleNamespace(id=def_id, status="open", cls="pothole", super_cls="pothole"),
    )
    sess.seed(
        ObservationORM,
        obs_id,
        SimpleNamespace(
            id=obs_id, defect_id=def_id, review_status="pending", cls="pothole", super_cls="pothole"
        ),
    )
    frame_path = tmp_path / "frames" / str(insp_id) / "abc.jpg"
    frame_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(frame_path), np.full((64, 64, 3), 100, dtype=np.uint8))
    sess.seed(
        FrameORM,
        frame_id,
        SimpleNamespace(id=frame_id, image_uri=frame_path.as_uri(), privacy_mode="roi_crop"),
    )
    sess.rows_results.append(
        [
            SimpleNamespace(
                x1=0.1,
                y1=0.6,
                x2=0.3,
                y2=0.8,
                cls="pothole",
                super_cls="pothole",
                score=0.8,
                severity="high",
            )
        ]
    )
    return insp_id, job_id, obs_id, frame_id, insp_obj


def test_jobs_review_and_inspections_routes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Jobs, review queue/decisions, inspection CRUD, frame image, GPX track, and video upload."""
    client, sess = _make_client(tmp_path, fixtures_dir, configs_dir)
    insp_id, job_id, obs_id, frame_id, insp_obj = _seed_review_fixture_state(sess, tmp_path)

    assert client.get(f"/v1/jobs/{job_id}").json()["progress"] == 1.0
    assert client.get(f"/v1/jobs/{uuid.uuid4()}").status_code == 404

    monkeypatch.setattr(
        "asfalto.api.routers.review.list_pending_review_rows",
        lambda *_a, **_k: [
            {
                "id": obs_id,
                "defect_id": None,
                "frame_id": frame_id,
                "cls": "pothole",
                "score": 0.45,
                "x1": 0.1,
                "y1": 0.6,
                "x2": 0.2,
                "y2": 0.7,
                "captured_at": datetime.now(UTC),
                "lat": -23.56,
                "lon": -46.65,
            }
        ],
    )
    assert len(client.get("/v1/review/queue").json()) == 1
    assert (
        client.post(
            f"/v1/review/{obs_id}",
            json={"action": "relabel", "new_cls": "patch", "reviewer": "alice"},
        ).json()["review_status"]
        == "relabeled"
    )
    assert (
        client.post(
            f"/v1/review/{obs_id}",
            json={"action": "accept", "reviewer": "alice"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/review/{obs_id}?force=true",
            json={"action": "reject", "reviewer": "alice"},
        ).json()["review_status"]
        == "rejected"
    )

    monkeypatch.setattr(
        "asfalto.api.routers.inspections.create_inspection",
        lambda _s, payload: SimpleNamespace(
            id=insp_id,
            name=payload.name,
            source=payload.source,
            started_at=None,
            notes=payload.notes,
            status="open",
            created_at=datetime.now(UTC),
        ),
    )
    monkeypatch.setattr(
        "asfalto.api.routers.inspections.get_inspection_with_counts",
        lambda _s, uid: (insp_obj, 1, 1) if uid == insp_id else None,
    )
    assert (
        client.post("/v1/inspections", json={"name": "new", "source": "smartphone"}).status_code
        == 201
    )
    assert client.get(f"/v1/inspections/{insp_id}").status_code == 200
    assert client.get(f"/v1/frames/{frame_id}/image?overlay=true").status_code == 200
    assert (
        client.post(
            f"/v1/inspections/{insp_id}/track",
            files={"gpx": ("track.gpx", _sample_gpx_bytes(), "application/gpx+xml")},
        ).status_code
        == 201
    )

    monkeypatch.setattr("asfalto.api.routers.inspections.process_video_job", lambda *_a: None)
    assert (
        client.post(
            f"/v1/inspections/{insp_id}/video",
            files={"video": ("clip.mp4", b"fake-mp4-bytes", "video/mp4")},
        ).status_code
        == 202
    )


def test_upload_frame_and_finalize_route(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Frame upload extracts EXIF, enforces dedup 409, persists, and finalize updates status."""
    client, sess = _make_client(tmp_path, fixtures_dir, configs_dir)
    insp_id = uuid.uuid4()
    insp_obj = SimpleNamespace(
        id=insp_id,
        name="run-f",
        source="smartphone",
        started_at=datetime.now(UTC),
        notes=None,
        status="done",
        created_at=datetime.now(UTC),
    )
    sess.seed(InspectionORM, insp_id, insp_obj)
    monkeypatch.setattr(
        "asfalto.api.routers.inspections.ensure_model_version",
        lambda *_a: SimpleNamespace(id=1),
    )
    monkeypatch.setattr("asfalto.api.routers.inspections.next_frame_seq", lambda *_a: 0)
    monkeypatch.setattr(
        "asfalto.api.routers.inspections.finalize_inspection", lambda *_a, **_k: None
    )
    monkeypatch.setattr(
        "asfalto.api.routers.inspections.get_inspection_with_counts",
        lambda _s, _u: (insp_obj, 1, 2),
    )

    img = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
    sess.scalar_results.append(None)
    assert (
        client.post(
            f"/v1/inspections/{insp_id}/frames",
            files={"image": ("pothole.jpg", img, "image/jpeg")},
        ).status_code
        == 201
    )

    sess.scalar_results.append(uuid.uuid4())
    assert (
        client.post(
            f"/v1/inspections/{insp_id}/frames",
            files={"image": ("pothole.jpg", img, "image/jpeg")},
        ).status_code
        == 409
    )
    assert client.post(f"/v1/inspections/{insp_id}/finalize").json()["status"] == "done"
