"""Benchmark CPU batch throughput for road frames."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from asfalto.config import get_settings
from asfalto.inference.pipeline import LocalPipelineOptions, load_local_pipeline


def run_batch_benchmark(
    *,
    n_frames: int = 200,
    models_dir: Path | None = None,
    images_dir: Path = Path("tests/fixtures/images"),
) -> dict[str, float | int]:
    """Process `n_frames` sequentially on CPU ONNX pipeline and report total elapsed time."""
    settings = get_settings()
    pipeline = load_local_pipeline(
        models_dir or settings.models_dir,
        LocalPipelineOptions(
            allowed_licenses=settings.allowed_licenses_set,
            allow_agpl=settings.allow_agpl,
            ort_threads=settings.ort_threads,
            configs_dir=settings.configs_dir,
        ),
    )
    paths = sorted(p for p in images_dir.glob("synthetic_*.jpg") if "blur" not in p.name)
    if not paths:
        raise FileNotFoundError(f"No fixture images found in {images_dir}")
    decoded = [cv2.imread(str(p)) for p in paths]
    frames: list[NDArray[np.uint8]] = [
        np.asarray(im, dtype=np.uint8) for im in decoded if im is not None
    ]

    pipeline.predict(frames[0])
    t0 = time.perf_counter()
    detections_count = 0
    for i in range(n_frames):
        resp = pipeline.predict(frames[i % len(frames)])
        detections_count += len(resp.detections)
    total_s = time.perf_counter() - t0

    return {
        "frames": n_frames,
        "detections": detections_count,
        "total_s": round(total_s, 3),
        "fps": round(n_frames / max(total_s, 1e-6), 2),
    }


def main() -> None:
    """CLI entrypoint for CPU batch throughput benchmarking."""
    parser = argparse.ArgumentParser(description="Benchmark CPU batch throughput.")
    parser.add_argument("--frames", type=int, default=200)
    parser.add_argument("--models-dir", type=Path, default=None)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    res = run_batch_benchmark(n_frames=args.frames, models_dir=args.models_dir)
    if args.as_json:
        sys.stdout.write(json.dumps(res) + "\n")
    else:
        sys.stdout.write(f"frames={res['frames']} total_s={res['total_s']} fps={res['fps']}\n")


if __name__ == "__main__":
    main()
