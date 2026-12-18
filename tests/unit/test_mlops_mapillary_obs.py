"""Unit tests for local MLflow registry/report, Mapillary client, and API observability."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from asfalto.api.main import create_app
from asfalto.config import Settings, get_settings
from asfalto.eval.report import generate_experiment_report
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline
from asfalto.ingest.mapillary import fetch_mapillary_metadata, validate_mapillary_bbox
from asfalto.mlops.import_bundle import (
    BundleImportOptions,
    BundleSpec,
    create_bundle,
    import_bundle,
)
from asfalto.mlops.registry import download_registered_model, promote_model, show_model
from asfalto.mlops.select_champion import select_and_promote
from asfalto.mlops.tracking import flatten_params, sanitize_metric_name


def test_mlflow_bundle_registry_select_and_report_local(fixtures_dir: Path, tmp_path: Path) -> None:
    """End-to-end local SQLite MLflow: import_bundle -> promote -> show -> download -> report."""
    tracking_uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"

    assert sanitize_metric_name("val_f1@0.5") == "val_f1_at_0.5"
    assert flatten_params({"a": {"b": 1}}) == {"a.b": "1"}

    det_bundle = create_bundle(
        tmp_path / "det.tar.zst",
        BundleSpec(
            onnx_path=fixtures_dir / "onnx" / "detector" / "model.onnx",
            model_card_path=fixtures_dir / "onnx" / "detector" / "model_card.json",
            metrics={"val_map50": 0.55, "val_f1@0.5": 0.60, "p95_ms": 120.0},
            params={"family": "canonical", "seed": 42},
        ),
    )
    _run_id, ver = import_bundle(
        det_bundle,
        BundleImportOptions(
            register_name="asfalto-detector",
            alias="challenger",
            tracking_uri=tracking_uri,
            origin="ci-smoke",
        ),
    )
    promote_model("asfalto-detector", version=ver, alias="champion", tracking_uri=tracking_uri)
    info = show_model("asfalto-detector", alias="champion", tracking_uri=tracking_uri)
    assert info["license"] == "Apache-2.0"

    onnx_p, card_p, card = download_registered_model(
        "asfalto-detector",
        alias="champion",
        cache_dir=tmp_path / "cache",
        tracking_uri=tracking_uri,
    )
    assert onnx_p.exists() and card_p.exists() and card.license == "Apache-2.0"

    winner = select_and_promote(
        "asfalto-detector",
        metric_key="val_map50",
        max_p95_ms=2000.0,
        tracking_uri=tracking_uri,
    )
    assert winner.version == ver

    md_path = generate_experiment_report(
        "asfalto-detection",
        tmp_path / "det_report.md",
        tracking_uri=tracking_uri,
    )
    md_text = md_path.read_text(encoding="utf-8")
    assert "| Run |" in md_text and "0.5500" in md_text


def test_mapillary_bbox_and_mocked_fetch() -> None:
    """Mapillary client validates bbox < 0.01 deg^2 and parses Graph API response offline."""
    validate_mapillary_bbox((-46.66, -23.57, -46.65, -23.56))
    with pytest.raises(ValueError, match=r"0\.01"):
        validate_mapillary_bbox((-47.0, -24.0, -46.0, -23.0))

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/images"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "12345",
                        "geometry": {"type": "Point", "coordinates": [-46.655, -23.565]},
                        "compass_angle": 90.0,
                        "captured_at": 1700000000000,
                        "thumb_1024_url": "https://example.invalid/12345.jpg",
                        "creator": {"username": "mapper"},
                    }
                ]
            },
        )

    fake_token = "test-placeholder"  # noqa: S105 - offline mock credential
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_client:
        items = fetch_mapillary_metadata(
            (-46.66, -23.57, -46.65, -23.56),
            token=fake_token,
            limit=10,
            client=mock_client,
        )
    assert len(items) == 1
    assert items[0]["id"] == "12345"


def test_api_observability_request_id_metrics_and_errors(
    tmp_path: Path, fixtures_dir: Path, configs_dir: Path
) -> None:
    """Verify X-Request-ID echo, Prometheus /metrics output, and 415/404/422 error schemas."""
    settings = Settings(
        MODEL_SOURCE="local",
        MODELS_DIR=fixtures_dir / "onnx",
        FRAMES_DIR=tmp_path / "frames",
        CONFIGS_DIR=configs_dir,
    )
    pipeline = load_local_pipeline(
        fixtures_dir / "onnx",
        LocalPipelineOptions(configs_dir=configs_dir, ort_threads=2),
    )
    app = create_app(settings=settings, pipeline_override=pipeline)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        sharp = (fixtures_dir / "images" / "synthetic_pothole_01.jpg").read_bytes()
        r_pred = client.post(
            "/v1/predict",
            headers={"X-Request-ID": "abc123"},
            files={"image": ("p1.jpg", sharp, "image/jpeg")},
        )
        assert r_pred.status_code == 200
        assert r_pred.headers["x-request-id"] == "abc123"

        r_metrics = client.get("/metrics")
        assert r_metrics.status_code == 200
        assert "asfalto_inference_seconds_bucket" in r_metrics.text
        assert "asfalto_detections_total" in r_metrics.text

        r_mime = client.post(
            "/v1/predict",
            files={"image": ("bad.txt", b"hello", "text/plain")},
        )
        assert r_mime.status_code == 415
        assert r_mime.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"

        r_bbox = client.get("/v1/defects?bbox=not,a,valid,bbox")
        assert r_bbox.status_code == 422
        assert r_bbox.json()["code"] == "INVALID_BBOX"

        assert client.get("/v1/inspections/not-a-uuid").status_code == 404
        assert client.get("/v1/defects/not-a-uuid").status_code == 404
        assert client.get("/v1/jobs/not-a-uuid").status_code == 404
