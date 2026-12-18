"""Benchmark `POST /v1/predict` latency (p50/p95/FPS)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np

from asfalto.config import get_settings


def run_benchmark(
    *,
    url: str,
    image_path: Path,
    n: int = 100,
    warmup: int = 10,
) -> dict[str, float | int]:
    """Run `warmup` + `n` sequential POST /v1/predict requests and compute latency percentiles."""
    img_bytes = image_path.read_bytes()
    endpoint = url.rstrip("/") + "/v1/predict"

    with httpx.Client(timeout=60.0) as client:
        for _ in range(warmup):
            r = client.post(endpoint, files={"image": (image_path.name, img_bytes, "image/jpeg")})
            r.raise_for_status()

        latencies_ms: list[float] = []
        t_start = time.perf_counter()
        for _ in range(n):
            t0 = time.perf_counter()
            r = client.post(endpoint, files={"image": (image_path.name, img_bytes, "image/jpeg")})
            r.raise_for_status()
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        total_s = time.perf_counter() - t_start

    latencies_arr = np.array(latencies_ms, dtype=np.float64)
    return {
        "n": n,
        "warmup": warmup,
        "p50_ms": round(float(np.percentile(latencies_arr, 50)), 2),
        "p95_ms": round(float(np.percentile(latencies_arr, 95)), 2),
        "mean_ms": round(float(np.mean(latencies_arr)), 2),
        "fps": round(n / max(total_s, 1e-6), 2),
    }


def main() -> None:
    """CLI entrypoint for HTTP prediction latency benchmarking."""
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Benchmark POST /v1/predict latency.")
    parser.add_argument("--url", default=settings.default_api_url)
    parser.add_argument("--image", type=Path, default=Path("data/demo/bench_1920x1080.jpg"))
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    res = run_benchmark(url=args.url, image_path=args.image, n=args.n, warmup=args.warmup)
    if args.as_json:
        sys.stdout.write(json.dumps(res) + "\n")
    else:
        sys.stdout.write(
            f"n={res['n']} p50={res['p50_ms']}ms p95={res['p95_ms']}ms fps={res['fps']}\n"
        )


if __name__ == "__main__":
    main()
