"""Offline tests for data download/validate, benchmarks, ONNX quantization, MLflow, and trainer."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import httpx
import numpy as np
import pytest

from asfalto.bench.api import run_benchmark
from asfalto.bench.batch import run_batch_benchmark
from asfalto.bench.spatial import run_spatial_benchmark
from asfalto.data.download import download_source, save_sources
from asfalto.data.manifest import build_split_manifest, write_split_manifest
from asfalto.data.validate import validate_dataset
from asfalto.eval.report import generate_experiment_report
from asfalto.export.quantize import (
    ImageFolderCalibrationReader,
    convert_onnx_fp16,
    quantize_onnx_dynamic_int8,
    quantize_onnx_static_int8,
)
from asfalto.mlops.registry import download_registered_model, promote_model, show_model
from asfalto.training.callbacks_mlflow import MlflowTrainConfig, MlflowTrainLogger


def test_download_and_validate_dataset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """Dataset downloader verifies SHA-256 & extracts; validator checks manifest & COCO files."""
    zip_bytes_path = tmp_path / "src_archive.zip"
    with zipfile.ZipFile(zip_bytes_path, "w") as zf:
        zf.writestr("hello.txt", "world")
    zip_raw = zip_bytes_path.read_bytes()

    sources_path = tmp_path / "sources.yaml"
    save_sources(
        {
            "sources": {
                "sample": {
                    "url": "https://example.org/sample.zip",
                    "dataset": "sample_ds",
                    "license": "CC BY 4.0",
                }
            }
        },
        sources_path,
    )

    class _FakeStream:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def __enter__(self) -> _FakeStream:
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_bytes(self, chunk_size: int = 1024) -> list[bytes]:
            return [self._payload]

    monkeypatch.setattr(
        "asfalto.data.download.httpx.stream", lambda *_a, **_k: _FakeStream(zip_raw)
    )
    raw_dir = tmp_path / "raw"
    assert download_source("sample", raw_dir, sources_path=sources_path, dry_run=True) is None
    downloaded = download_source("sample", raw_dir, sources_path=sources_path)
    assert downloaded is not None and (raw_dir / "sample_ds" / "hello.txt").exists()

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        save_sources(
            {
                "sources": {
                    "sample": {
                        "url": "https://example.org/sample.zip",
                        "dataset": "sample_ds",
                        "license": "CC BY 4.0",
                        "sha256": "0" * 64,
                    }
                }
            },
            sources_path,
        )
        download_source("sample", raw_dir, sources_path=sources_path)

    splits_root = tmp_path / "splits"
    processed_root = tmp_path / "processed"
    (processed_root / "demo").mkdir(parents=True)
    split_files: dict[str, list[tuple[str, Path]]] = {}
    for split in ("train", "val", "test"):
        img_file = processed_root / "demo" / f"{split}.jpg"
        img_file.write_bytes(b"img")
        p = processed_root / "demo" / f"{split}.json"
        p.write_text(
            json.dumps(
                {
                    "images": [{"id": 1, "file_name": f"{split}.jpg"}],
                    "annotations": [],
                    "categories": [],
                }
            ),
            encoding="utf-8",
        )
        split_files[split] = [(f"{split}.jpg", img_file)]
    manifest = build_split_manifest(dataset="demo", seed=42, splits=split_files)
    write_split_manifest(manifest, splits_root / "demo")
    assert validate_dataset("demo", splits_root=splits_root, processed_root=processed_root) == {
        "train": 1,
        "val": 1,
        "test": 1,
    }


def test_benchmarks_offline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """API, batch CPU, and spatial benchmarks compute metrics cleanly with fake backends."""
    img_path = fixtures_dir / "images" / "synthetic_pothole_01.jpg"
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json={"detections": []}))
    orig_client = httpx.Client
    monkeypatch.setattr(
        "asfalto.bench.api.httpx.Client",
        lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}),
    )
    api_res = run_benchmark(url="http://localhost:8000", image_path=img_path, n=3, warmup=1)
    assert api_res["n"] == 3

    batch_res = run_batch_benchmark(
        n_frames=2, models_dir=fixtures_dir / "onnx", images_dir=fixtures_dir / "images"
    )
    assert batch_res["frames"] == 2

    class _FakeConn:
        def __enter__(self) -> _FakeConn:
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

        def execute(self, _stmt: Any, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: ["Index Scan using ix_defects_geom"]),
                all=lambda: [],
            )

    class _FakeEngine:
        def begin(self) -> _FakeConn:
            return _FakeConn()

        def dispose(self) -> None:
            return None

    monkeypatch.setattr("asfalto.bench.spatial.get_engine", _FakeEngine)
    spatial_res = run_spatial_benchmark(n_defects=100, n_queries=3)
    assert spatial_res["uses_gist"] is True


def test_quantize_wrappers_offline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """ONNX quantization wrappers and FP16 converter write expected outputs."""
    img_path = tmp_path / "c.jpg"
    cv2.imwrite(str(img_path), np.full((32, 32, 3), 120, dtype=np.uint8))
    reader = ImageFolderCalibrationReader([img_path], input_name="images", input_size=(32, 32))
    first = reader.get_next()
    assert first is not None and "images" in first
    assert reader.get_next() is None

    monkeypatch.setattr("asfalto.export.quantize.quantize_dynamic", lambda **_k: None)
    monkeypatch.setattr("asfalto.export.quantize.quantize_static", lambda **_k: None)
    monkeypatch.setitem(
        sys.modules,
        "onnxconverter_common.float16",
        SimpleNamespace(convert_float_to_float16=lambda m, keep_io_types=True: m),
    )
    src_onnx = fixtures_dir / "onnx" / "dummy_detector.onnx"
    assert quantize_onnx_dynamic_int8(src_onnx, tmp_path / "dyn.onnx").name == "dyn.onnx"
    assert (
        quantize_onnx_static_int8(src_onnx, tmp_path / "stat.onnx", [img_path]).name == "stat.onnx"
    )
    assert convert_onnx_fp16(src_onnx, tmp_path / "fp16.onnx").exists()


def test_registry_report_and_training_logger(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """MLflow registry helpers, experiment report generator, and training logger work offline."""
    src_onnx = fixtures_dir / "onnx" / "dummy_detector.onnx"
    card_bytes = (fixtures_dir / "onnx" / "model_card.json").read_bytes()

    class _FakeClient:
        def __init__(self, *_a: Any) -> None:
            return None

        def get_model_version(self, _name: str, _ver: str) -> SimpleNamespace:
            return SimpleNamespace(tags={"license": "Apache-2.0"})

        def set_registered_model_alias(self, *_a: Any) -> None:
            return None

        def get_model_version_by_alias(self, _name: str, _alias: str) -> SimpleNamespace:
            return SimpleNamespace(
                version="1",
                run_id="run-1",
                tags={"license": "Apache-2.0", "family": "dfine"},
                source="s",
            )

        def get_experiment_by_name(self, name: str) -> SimpleNamespace:
            return SimpleNamespace(experiment_id="exp-1", name=name)

        def search_runs(self, **_k: Any) -> list[SimpleNamespace]:
            return [
                SimpleNamespace(
                    info=SimpleNamespace(run_id="abcdef1234"),
                    data=SimpleNamespace(
                        tags={"mlflow.runName": "r1", "family": "dfine", "license": "Apache-2.0"},
                        params={},
                        metrics={"val_map50": 0.55, "val_map50_95": 0.3, "val_f1_at_0.5": 0.6},
                    ),
                )
            ]

    def _dl_artifacts(artifact_uri: str, dst_path: str) -> str:
        d = Path(dst_path) / "model"
        d.mkdir(parents=True, exist_ok=True)
        (d / "model.onnx").write_bytes(src_onnx.read_bytes())
        (d / "model_card.json").write_bytes(card_bytes)
        return str(d)

    monkeypatch.setattr("asfalto.mlops.registry.configure_mlflow", _FakeClient)
    monkeypatch.setattr("asfalto.eval.report.configure_mlflow", _FakeClient)
    monkeypatch.setattr("asfalto.mlops.registry.mlflow.artifacts.download_artifacts", _dl_artifacts)
    assert promote_model("asfalto-detector", version="1")["license"] == "Apache-2.0"
    assert show_model("asfalto-detector")["version"] == "1"
    onnx_out, _cpath, card = download_registered_model(
        "asfalto-detector", cache_dir=tmp_path / "cache"
    )
    assert onnx_out.exists() and card.family == "canonical"

    report_path = generate_experiment_report("asfalto-det", tmp_path / "rep.md")
    assert "0.5500" in report_path.read_text(encoding="utf-8")

    with MlflowTrainLogger(
        MlflowTrainConfig(experiment="exp", run_name="off", params={"lr": 1e-4}, enabled=False)
    ) as logger:
        logger.log_metrics({"val/loss": 0.1}, step=1)
        assert logger.run_id == "offline"
