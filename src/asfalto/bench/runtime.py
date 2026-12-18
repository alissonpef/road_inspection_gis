"""Benchmark ONNX Runtime providers (CPU FP32/INT8, CUDA FP32/FP16) and log to MLflow."""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import platform
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import mlflow
import numpy as np
import onnxruntime as ort
from mlflow.exceptions import MlflowException
from numpy.typing import NDArray

from asfalto.config import get_settings
from asfalto.export.quantize import convert_onnx_fp16, quantize_onnx_dynamic_int8
from asfalto.inference.adapters import get_detector_adapter
from asfalto.inference.session import OrtSessionConfig, create_ort_session, load_model_card
from asfalto.mlops.registry import download_registered_model
from asfalto.mlops.tracking import configure_mlflow, ensure_experiment
from asfalto.schemas.model_card import ModelCard

logger = logging.getLogger(__name__)
_INT8_DRIFT_LIMIT = 0.03


@dataclass(frozen=True)
class RuntimeBenchConfig:
    """Parameters governing an ONNX Runtime provider benchmark run."""

    model_spec: str
    providers_list: list[str]
    image_path: Path
    n: int = 100
    warmup: int = 10
    ort_threads: int = 4
    log_mlflow: bool = True
    tracking_uri: str | None = None


def _peak_rss_mb() -> float:
    """Return approximate process RSS in MB across POSIX hosts (0.0 where `resource` is absent)."""
    try:
        resource_mod = importlib.import_module("resource")
        usage = float(resource_mod.getrusage(resource_mod.RUSAGE_SELF).ru_maxrss)
    except (ImportError, AttributeError, OSError):
        return 0.0
    return round(usage / 1024.0, 2)


def _hardware_tag() -> str:
    cpu = platform.processor() or platform.machine() or "unknown-cpu"
    has_cuda = "CUDAExecutionProvider" in ort.get_available_providers()
    gpu = "cuda" if has_cuda else "none"
    return f"{cpu[:48]}/{gpu}"


def _resolve_model_spec(
    model_spec: str,
    *,
    cache_dir: Path,
    tracking_uri: str | None,
) -> tuple[Path, ModelCard]:
    cand_path = Path(model_spec)
    if cand_path.exists():
        onnx_p = (cand_path / "model.onnx") if cand_path.is_dir() else cand_path
        card_p = (
            (cand_path / "model_card.json")
            if cand_path.is_dir()
            else (cand_path.parent / "model_card.json")
        )
        return onnx_p, load_model_card(card_p)

    name, alias = model_spec.split("@", 1) if "@" in model_spec else (model_spec, "champion")
    onnx_p, _card_p, card = download_registered_model(
        name,
        alias=alias,
        cache_dir=cache_dir,
        tracking_uri=tracking_uri,
    )
    return onnx_p, card


def _bench_single_session(
    onnx_path: Path,
    card: ModelCard,
    bgr_image: NDArray[np.uint8],
    providers: list[str],
    cfg: RuntimeBenchConfig,
) -> tuple[dict[str, Any], list[NDArray[np.float32]]]:
    sess = create_ort_session(
        onnx_path,
        card,
        OrtSessionConfig(
            allow_agpl=True,
            ort_threads=cfg.ort_threads,
            providers=providers,
            verify_checksum=False,
        ),
    )
    in_name = card.input_name or sess.get_inputs()[0].name
    out_names = [o.name for o in sess.get_outputs()]
    adapter = get_detector_adapter(card.family)

    last_out: list[NDArray[np.float32]] = []
    for _ in range(cfg.warmup):
        tensor = adapter.preprocess(bgr_image, card)
        last_out = [np.asarray(o, dtype=np.float32) for o in sess.run(out_names, {in_name: tensor})]

    latencies_ms: list[float] = []
    t_start = time.perf_counter()
    for _ in range(cfg.n):
        t0 = time.perf_counter()
        tensor = adapter.preprocess(bgr_image, card)
        last_out = [np.asarray(o, dtype=np.float32) for o in sess.run(out_names, {in_name: tensor})]
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    total_s = time.perf_counter() - t_start

    latencies_arr = np.array(latencies_ms, dtype=np.float64)
    metrics: dict[str, Any] = {
        "p50_ms": round(float(np.percentile(latencies_arr, 50)), 3),
        "p95_ms": round(float(np.percentile(latencies_arr, 95)), 3),
        "fps": round(cfg.n / max(total_s, 1e-6), 2),
        "peak_rss_mb": _peak_rss_mb(),
    }
    return metrics, last_out


def _proxy_delta_map50(
    ref_outputs: list[NDArray[np.float32]],
    cand_outputs: list[NDArray[np.float32]],
) -> float:
    if not ref_outputs or not cand_outputs:
        return 0.0
    diffs = [
        float(np.mean(np.abs(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64))))
        for a, b in zip(ref_outputs, cand_outputs, strict=False)
        if a.shape == b.shape
    ]
    return round(float(np.mean(diffs)) if diffs else 0.0, 5)


def _prepare_provider_target(
    prov_key: str,
    onnx_path: Path,
    tmp_dir: Path,
) -> tuple[Path, list[str], str] | None:
    if prov_key == "cpu":
        return onnx_path, ["CPUExecutionProvider"], "ok"
    if prov_key == "cpu-int8":
        q_path = tmp_dir / "model_int8.onnx"
        try:
            quantize_onnx_dynamic_int8(onnx_path, q_path)
        except (RuntimeError, ValueError, OSError) as exc:
            logger.warning("INT8 quantization skipped (%s); benchmarking FP32 copy.", exc)
            shutil.copy2(onnx_path, q_path)
            return q_path, ["CPUExecutionProvider"], "fallback_fp32"
        return q_path, ["CPUExecutionProvider"], "ok"
    if prov_key in {"cuda", "cuda-fp16"}:
        if "CUDAExecutionProvider" not in ort.get_available_providers():
            return None
        ep_list = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        if prov_key == "cuda-fp16":
            return convert_onnx_fp16(onnx_path, tmp_dir / "model_fp16.onnx"), ep_list, "ok"
        return onnx_path, ep_list, "ok"
    raise ValueError(f"Unknown provider key: {prov_key}")


def _log_results_to_mlflow(
    results: dict[str, dict[str, Any]],
    card: ModelCard,
    cfg: RuntimeBenchConfig,
) -> None:
    try:
        configure_mlflow(cfg.tracking_uri)
        exp_id = ensure_experiment("asfalto-runtime-bench", tracking_uri=cfg.tracking_uri)
        hw = _hardware_tag()
        for prov_key, metrics in results.items():
            if metrics.get("status") == "unavailable":
                continue
            with mlflow.start_run(
                experiment_id=exp_id,
                run_name=f"{card.name}-{card.version}-{prov_key}",
                tags={"hardware": hw, "provider": prov_key, "model": cfg.model_spec},
            ):
                mlflow.log_params(
                    {
                        "model": cfg.model_spec,
                        "family": card.family,
                        "license": card.license,
                        "provider": prov_key,
                        "n": str(cfg.n),
                        "ort_threads": str(cfg.ort_threads),
                        "status": str(metrics.get("status", "ok")),
                    }
                )
                mlflow.log_metrics(
                    {
                        "p50_ms": float(metrics["p50_ms"]),
                        "p95_ms": float(metrics["p95_ms"]),
                        "fps": float(metrics["fps"]),
                        "peak_rss_mb": float(metrics["peak_rss_mb"]),
                        "delta_map50": float(metrics["delta_map50"]),
                    }
                )
    except (MlflowException, OSError) as exc:
        logger.warning("Failed to log runtime benchmark to MLflow: %s", exc)


@dataclass(frozen=True)
class _ProviderRunContext:
    onnx_path: Path
    card: ModelCard
    bgr: NDArray[np.uint8]
    tmp_dir: Path
    cfg: RuntimeBenchConfig


def _benchmark_provider(
    raw_key: str,
    ctx: _ProviderRunContext,
    ref_outputs: list[NDArray[np.float32]],
) -> tuple[dict[str, Any], list[NDArray[np.float32]]]:
    prov_key = raw_key.strip()
    prepared = _prepare_provider_target(prov_key, ctx.onnx_path, ctx.tmp_dir)
    if prepared is None:
        return {"status": "unavailable"}, ref_outputs
    target_onnx, ep_list, status = prepared
    metrics, outs = _bench_single_session(target_onnx, ctx.card, ctx.bgr, ep_list, ctx.cfg)
    if prov_key == "cpu" or not ref_outputs:
        ref_outputs, delta = outs, 0.0
    else:
        delta = _proxy_delta_map50(ref_outputs, outs)
        if prov_key == "cpu-int8" and delta > _INT8_DRIFT_LIMIT:
            status = "rejected"
    metrics["delta_map50"] = delta
    metrics["status"] = status
    return metrics, ref_outputs


def benchmark_runtime(cfg: RuntimeBenchConfig) -> dict[str, dict[str, Any]]:
    """Run runtime benchmark across requested providers and log to `asfalto-runtime-bench`."""
    settings = get_settings()
    onnx_path, card = _resolve_model_spec(
        cfg.model_spec,
        cache_dir=settings.models_cache_dir,
        tracking_uri=cfg.tracking_uri,
    )
    decoded = cv2.imread(str(cfg.image_path))
    if decoded is None:
        raise FileNotFoundError(f"Benchmark image unreadable: {cfg.image_path}")
    bgr: NDArray[np.uint8] = np.asarray(decoded, dtype=np.uint8)

    results: dict[str, dict[str, Any]] = {}
    ref_outputs: list[NDArray[np.float32]] = []
    with tempfile.TemporaryDirectory(prefix="asfalto_bench_") as tmp:
        ctx = _ProviderRunContext(
            onnx_path=onnx_path,
            card=card,
            bgr=bgr,
            tmp_dir=Path(tmp),
            cfg=cfg,
        )
        for raw_key in cfg.providers_list:
            prov_key = raw_key.strip()
            results[prov_key], ref_outputs = _benchmark_provider(prov_key, ctx, ref_outputs)

    if cfg.log_mlflow:
        _log_results_to_mlflow(results, card, cfg)
    return results


def main() -> None:
    """CLI entrypoint for ONNX Runtime provider benchmarking."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Benchmark ONNX Runtime providers.")
    parser.add_argument("--model", required=True, help="e.g. asfalto-detector@champion or path")
    parser.add_argument("--providers", default="cpu,cpu-int8")
    parser.add_argument("--image", type=Path, default=Path("data/demo/bench_1920x1080.jpg"))
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--tracking-uri", default=None)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    img_path = (
        args.image
        if args.image.exists()
        else Path("tests/fixtures/images/synthetic_pothole_01.jpg")
    )
    res = benchmark_runtime(
        RuntimeBenchConfig(
            model_spec=args.model,
            providers_list=[p for p in args.providers.split(",") if p.strip()],
            image_path=img_path,
            n=args.n,
            warmup=args.warmup,
            ort_threads=args.threads,
            log_mlflow=not args.no_mlflow,
            tracking_uri=args.tracking_uri,
        )
    )
    sys.stdout.write(json.dumps(res, indent=None if args.as_json else 2) + "\n")


if __name__ == "__main__":
    main()
