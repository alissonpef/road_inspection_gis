"""Offline unit tests for ingest workers, privacy anonymizer, and geo helpers."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import cv2
import httpx
import numpy as np
import pytest

from asfalto.config import Settings
from asfalto.geo.osm_import import import_geojson_segments
from asfalto.geo.synthetic import load_route_linestring, sample_route_points
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline
from asfalto.ingest.frame_service import (
    FramePersistInput,
    image_path_from_uri,
    persist_frame_and_observations,
)
from asfalto.ingest.mapillary import MapillaryIngestConfig, ingest_mapillary_bbox
from asfalto.ingest.seed import DemoSeedConfig, seed_demo
from asfalto.ingest.video import VideoIngestRequest, _build_sample_plan, process_video_job
from asfalto.privacy.anonymizer import _blur_region, apply_privacy_transform, apply_roi_crop
from asfalto.schemas.primitives import GeoPoint, GeoSource


class _SessionRecorder:
    def __init__(self, job_obj: Any = None) -> None:
        self.added: list[Any] = []
        self.executed: list[Any] = []
        self.committed = False
        self.job = job_obj

    def __enter__(self) -> _SessionRecorder:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def get(self, _cls: Any, _uid: Any) -> Any:
        return self.job

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        self.added.extend(objs)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.committed = True

    def execute(self, stmt: Any, *_args: Any, **_kwargs: Any) -> SimpleNamespace:
        self.executed.append(stmt)
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalar_one=lambda: 0)


def _create_tiny_mp4(path: Path, n_frames: int = 8) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4.0, (160, 120))
    for i in range(n_frames):
        frame = np.full((120, 160, 3), 80 + i * 10, dtype=np.uint8)
        cv2.line(frame, (10, 80), (150, 80), (240, 240, 240), 2)
        writer.write(frame)
    writer.release()


def test_frame_service_and_privacy_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Frame persistence stores JPEG + observations; privacy handles ROI bounds & EgoBlur stubs."""
    with pytest.raises(ValueError, match="top_ratio"):
        apply_roi_crop(np.zeros((10, 10, 3), dtype=np.uint8), top_ratio=1.2)

    img = np.full((64, 64, 3), 200, dtype=np.uint8)
    _blur_region(img, (10, 10, 40, 40))
    _blur_region(img, (50, 50, 20, 20))

    ego_dir = tmp_path / "egoblur"
    ego_dir.mkdir()
    (ego_dir / "ego_blur_face.jit").write_bytes(b"stub")

    class _FakeModel:
        def eval(self) -> _FakeModel:
            return self

        def __call__(self, _tensor: Any) -> tuple[Any, Any, Any]:
            return (
                np.array([[2.0, 2.0, 30.0, 30.0], [40.0, 40.0, 50.0, 50.0]]),
                np.array([0, 0]),
                np.array([0.9, 0.1]),
            )

    class _NoGrad:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_a: Any) -> None:
            return None

    fake_torch = SimpleNamespace(
        jit=SimpleNamespace(load=lambda *_a, **_k: _FakeModel()),
        from_numpy=lambda x: x,
        no_grad=_NoGrad,
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    out_img, blurred = apply_privacy_transform(img, mode="egoblur", egoblur_dir=ego_dir)
    assert blurred is True
    assert out_img.shape == img.shape

    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(ort_threads=1, skip_unusable=True, configs_dir=configs_dir),
    )
    bgr = np.asarray(
        cv2.imread(str(fixtures_dir / "images" / "synthetic_pothole_01.jpg")), dtype=np.uint8
    )
    pred = pipeline.predict(bgr)
    cfg = Settings(FRAMES_DIR=tmp_path / "frames", CONFIGS_DIR=configs_dir, PRIVACY_MODE="none")
    sess = _SessionRecorder()
    frame_row, obs_rows = persist_frame_and_observations(
        cast(Any, sess),
        FramePersistInput(
            inspection_id=uuid.uuid4(),
            seq=0,
            img_sha256="abc123",
            bgr_image=bgr,
            prediction=pred,
            model_version_id=1,
            point=GeoPoint(lat=-23.56, lon=-46.65, heading_deg=45.0),
            geo_source=GeoSource.EXIF,
            captured_at=datetime.now(UTC),
        ),
        cfg,
    )
    assert image_path_from_uri(frame_row.image_uri).exists()
    assert len(obs_rows) == len(pred.detections)


def test_video_ingest_worker_offline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Video ingest extracts frames along GPX/fallback plan and finalizes job."""
    video_path = tmp_path / "clip.mp4"
    _create_tiny_mp4(video_path, n_frames=8)
    if not video_path.exists() or video_path.stat().st_size == 0:
        pytest.skip("OpenCV mp4v codec unavailable")

    gpx_path = tmp_path / "track.gpx"
    gpx_path.write_text(
        '<gpx version="1.1"><trk><trkseg>'
        '<trkpt lat="-23.5614" lon="-46.6565"><time>2026-12-13T12:00:00Z</time></trkpt>'
        '<trkpt lat="-23.5619" lon="-46.6560"><time>2026-12-13T12:00:02Z</time></trkpt>'
        "</trkseg></trk></gpx>",
        encoding="utf-8",
    )

    cfg = Settings(
        FRAMES_DIR=tmp_path / "frames", CONFIGS_DIR=configs_dir, VIDEO_FALLBACK_STEP_S=0.5
    )
    req = VideoIngestRequest(
        job_id=uuid.uuid4(),
        inspection_id=uuid.uuid4(),
        video_path=video_path,
        gpx_path=gpx_path,
        sample_every_m=5.0,
        clock_offset_s=0.0,
    )
    assert len(_build_sample_plan(req, 2.0, cfg)) >= 1
    assert (
        len(
            _build_sample_plan(
                VideoIngestRequest(req.job_id, req.inspection_id, video_path, None, 5.0, 0.0),
                1.0,
                cfg,
            )
        )
        >= 2
    )

    job_obj = SimpleNamespace(
        id=req.job_id,
        status="queued",
        progress=0.0,
        error=None,
        started_at=None,
        finished_at=None,
    )
    sess = _SessionRecorder(job_obj=job_obj)
    monkeypatch.setattr("asfalto.ingest.video.make_session_factory", lambda *_a: lambda: sess)
    monkeypatch.setattr(
        "asfalto.ingest.video.ensure_model_version",
        lambda *_a: SimpleNamespace(id=1),
    )
    monkeypatch.setattr("asfalto.ingest.video.next_frame_seq", lambda *_a: 0)
    monkeypatch.setattr("asfalto.ingest.video.finalize_inspection", lambda *_a, **_k: None)

    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(ort_threads=1, skip_unusable=True, configs_dir=configs_dir),
    )
    process_video_job(req, pipeline, cfg)
    assert job_obj.status == "done"
    assert job_obj.progress == 1.0


def test_mapillary_and_demo_seed_with_mock_transport(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """Mapillary ingester and demo_seed execute end-to-end against MockTransport."""
    img_bytes = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()

    def _handler(request: httpx.Request) -> httpx.Response:
        if "graph.mapillary.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "m1",
                            "thumb_1024_url": "https://cdn.example/m1.jpg",
                            "computed_geometry": {"type": "Point", "coordinates": [-46.65, -23.56]},
                            "compass_angle": 90.0,
                            "captured_at": 1700000000000,
                            "creator": {"username": "driver"},
                        }
                    ]
                },
            )
        if "cdn.example" in str(request.url):
            return httpx.Response(200, content=img_bytes)
        if request.url.path == "/v1/inspections":
            return httpx.Response(201, json={"id": "insp-1"})
        if request.url.path.endswith("/frames"):
            return httpx.Response(201, json={"frame_id": "f1"})
        if request.url.path.endswith("/finalize"):
            return httpx.Response(200, json={"status": "done"})
        return httpx.Response(404)

    transport = httpx.MockTransport(_handler)
    orig_client = httpx.Client

    def _patched_client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return orig_client(*args, **kwargs)

    monkeypatch.setattr("asfalto.ingest.mapillary.httpx.Client", _patched_client)
    monkeypatch.setattr("asfalto.ingest.seed.httpx.Client", _patched_client)

    api_headers_val = "demo-hdr"
    m_res = ingest_mapillary_bbox(
        MapillaryIngestConfig(
            bbox=(-46.66, -23.57, -46.64, -23.55),
            api_url="http://localhost:8000",
            token=api_headers_val,
            limit=5,
        )
    )
    assert m_res["uploaded"] == 1

    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    (samples_dir / "s1.jpg").write_bytes(img_bytes)
    route_path = Path("configs/demo/route_demo.geojson")
    assert load_route_linestring(route_path).length > 0
    assert len(sample_route_points(route_path, 3, spacing_m=100.0)) == 3
    assert (
        seed_demo(DemoSeedConfig(route_path=route_path, images_dir=samples_dir, n_frames=1))
        == "insp-1"
    )


def test_osm_geojson_import_offline(tmp_path: Path) -> None:
    """OSM GeoJSON segment importer splits MultiLineStrings and commits rows."""
    geojson_path = tmp_path / "osm.geojson"
    geojson_path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "MultiLineString",
                            "coordinates": [[[-46.656, -23.561], [-46.655, -23.561]]],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    sess = _SessionRecorder()
    count = import_geojson_segments(
        cast(Any, sess), geojson_path, source="osm", segment_length_m=30.0
    )
    assert count >= 1
    assert sess.committed is True
