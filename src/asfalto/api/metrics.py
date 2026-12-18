"""Prometheus metrics for inference latency and detected classes."""

from __future__ import annotations

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

INFERENCE_SECONDS = Histogram(
    "asfalto_inference_seconds",
    "End-to-end inference pipeline latency in seconds.",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
)

DETECTIONS_TOTAL = Counter(
    "asfalto_detections_total",
    "Total road defects detected, labeled by canonical class.",
    labelnames=("cls",),
)


def metrics_response() -> Response:
    """Serialize Prometheus registry text output for `GET /metrics`."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
