"""Structured JSON request logging helpers with X-Request-ID propagation."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

request_logger = logging.getLogger("asfalto.access")


def configure_json_logging() -> None:
    """Configure access logger to emit single-line JSON records to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    request_logger.handlers = [handler]
    request_logger.setLevel(logging.INFO)
    request_logger.propagate = False


async def log_http_request(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach/propagate `X-Request-ID` and emit 1 JSON log line per HTTP request."""
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = req_id
    t0 = time.perf_counter()
    response = await call_next(request)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    response.headers["X-Request-ID"] = req_id

    pipeline = getattr(request.app.state, "pipeline", None)
    model_versions = pipeline.model_versions if pipeline is not None else {}
    log_entry = {
        "request_id": req_id,
        "method": request.method,
        "route": request.url.path,
        "status": response.status_code,
        "latency_ms": latency_ms,
        "model_versions": model_versions,
    }
    request_logger.info(json.dumps(log_entry, separators=(",", ":")))
    return response
