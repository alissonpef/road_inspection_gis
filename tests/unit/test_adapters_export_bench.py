"""Unit tests for RF-DETR/D-FINE/YOLO adapters, ModelCard builder, quantizer, and runtime bench."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np

from asfalto.bench.runtime import RuntimeBenchConfig, benchmark_runtime
from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card
from asfalto.export.quantize import ImageFolderCalibrationReader, quantize_onnx_dynamic_int8
from asfalto.inference.adapters import DFineAdapter, RfDetrAdapter, YoloE2EAdapter
from asfalto.schemas.model_card import ModelCard


def _card(family: Literal["rfdetr", "dfine", "yolo_e2e", "canonical"]) -> ModelCard:
    return ModelCard(
        name="asfalto-detector",
        task="detection",
        family=family,
        version="1.0.0",
        license="Apache-2.0",
        weights_origin="unit-test",
        classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
        input_size=(640, 640),
        opset=17,
        precision="fp32",
        metrics={"val_map50": 0.5},
        dataset_manifest_sha256="0" * 64,
        git_sha="abc1234",
        onnx_sha256="0" * 64,
    )


def test_rfdetr_dfine_yolo_adapters_postprocess() -> None:
    """All detector adapters translate family-specific tensors to normalized RawDet."""
    rf = RfDetrAdapter()
    dets = np.array([[[0.5, 0.7, 0.2, 0.2], [0.2, 0.3, 0.1, 0.1]]], dtype=np.float32)
    logits = np.array(
        [[[-4.0, -4.0, -4.0, 2.5, -5.0], [-4.0, -4.0, -4.0, -4.0, 5.0]]],
        dtype=np.float32,
    )
    out_rf = rf.postprocess({"dets": dets, "labels": logits}, _card("rfdetr"), score_threshold=0.5)
    assert len(out_rf) == 1
    assert out_rf[0].cls_idx == 3
    assert 0.39 < out_rf[0].x1 < 0.41 and 0.59 < out_rf[0].x2 < 0.61

    out_rf_can = rf.postprocess(
        {
            "boxes": np.array([[[0.1, 0.2, 0.3, 0.4]]], dtype=np.float32),
            "scores": np.array([[0.85]], dtype=np.float32),
            "labels": np.array([[1]], dtype=np.float32),
        },
        _card("rfdetr"),
        score_threshold=0.5,
    )
    assert len(out_rf_can) == 1 and out_rf_can[0].cls_idx == 1

    df = DFineAdapter()
    out_df = df.postprocess(
        {
            "boxes": np.array([[[64.0, 128.0, 320.0, 512.0]]], dtype=np.float32),
            "scores": np.array([[0.77]], dtype=np.float32),
            "labels": np.array([[2]], dtype=np.float32),
        },
        _card("dfine"),
        score_threshold=0.5,
    )
    assert len(out_df) == 1
    assert out_df[0].cls_idx == 2
    assert abs(out_df[0].x1 - 0.1) < 1e-4 and abs(out_df[0].x2 - 0.5) < 1e-4

    yl = YoloE2EAdapter()
    out_yl = yl.postprocess(
        {
            "output0": np.array(
                [[[64.0, 64.0, 192.0, 192.0, 0.88, 0.0], [0.0, 0.0, 10.0, 10.0, 0.1, 3.0]]],
                dtype=np.float32,
            )
        },
        _card("yolo_e2e"),
        score_threshold=0.5,
    )
    assert len(out_yl) == 1 and out_yl[0].cls_idx == 0

    # Raw YOLO anchor tensor [1, 4+C, A] with NMS
    raw_yolo = np.zeros((1, 8, 12), dtype=np.float32)
    raw_yolo[0, :4, 0] = [160.0, 160.0, 80.0, 80.0]
    raw_yolo[0, 7, 0] = 0.91
    out_raw_yl = yl.postprocess({"output0": raw_yolo}, _card("yolo_e2e"), score_threshold=0.5)
    assert len(out_raw_yl) == 1 and out_raw_yl[0].cls_idx == 3


def test_model_card_builder_and_dynamic_quantize(fixtures_dir: Path, tmp_path: Path) -> None:
    """build_model_card computes ONNX SHA-256 and quantize_onnx_dynamic_int8 produces valid file."""
    src_onnx = fixtures_dir / "onnx" / "detector" / "model.onnx"
    card = build_model_card(
        src_onnx,
        ModelCardSpec(
            name="asfalto-detector",
            task="detection",
            family="canonical",
            version="0.1.0-test",
            license_spdx="Apache-2.0",
            weights_origin="fixture",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(384, 640),
            opset=17,
            precision="fp32",
            metrics={"val_map50": 0.5},
            dataset_manifest_sha256="0" * 64,
        ),
    )
    assert len(card.onnx_sha256) == 64
    card_file = write_model_card(card, tmp_path / "model_card.json")
    assert card_file.exists()

    q_path = quantize_onnx_dynamic_int8(src_onnx, tmp_path / "model_int8.onnx")
    assert q_path.exists()

    imgs = sorted((fixtures_dir / "images").glob("synthetic_pothole_*.jpg"))[:2]
    reader = ImageFolderCalibrationReader(imgs, input_size=(64, 64))
    batch1 = reader.get_next()
    assert batch1 is not None and batch1["images"].shape == (1, 3, 64, 64)
    assert reader.get_next() is not None
    assert reader.get_next() is None


def test_runtime_benchmark_local_cpu_and_int8(fixtures_dir: Path) -> None:
    """Runtime bench measures cpu + cpu-int8 latency locally without network/MLflow."""
    res = benchmark_runtime(
        RuntimeBenchConfig(
            model_spec=str(fixtures_dir / "onnx" / "detector"),
            providers_list=["cpu", "cpu-int8"],
            image_path=fixtures_dir / "images" / "synthetic_pothole_01.jpg",
            n=3,
            warmup=1,
            ort_threads=2,
            log_mlflow=False,
        )
    )
    assert res["cpu"]["p95_ms"] > 0
    assert res["cpu-int8"]["delta_map50"] is not None
