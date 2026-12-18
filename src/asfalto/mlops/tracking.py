"""MLflow tracking configuration helpers (PRD Section 5.9)."""

from __future__ import annotations

import logging
from typing import Any

import mlflow
from mlflow.tracking import MlflowClient

from asfalto.config import get_settings

logger = logging.getLogger(__name__)


def configure_mlflow(tracking_uri: str | None = None) -> MlflowClient:
    """Configure MLflow tracking URI and return an `MlflowClient`."""
    uri = tracking_uri or get_settings().mlflow_tracking_uri
    mlflow.set_tracking_uri(uri)
    return MlflowClient(tracking_uri=uri)


def ensure_experiment(name: str, *, tracking_uri: str | None = None) -> str:
    """Get or create an MLflow experiment by name and return its experiment_id."""
    client = configure_mlflow(tracking_uri)
    exp = client.get_experiment_by_name(name)
    if exp is not None:
        return str(exp.experiment_id)
    return str(client.create_experiment(name))


def sanitize_metric_name(name: str) -> str:
    """Sanitize metric names for MLflow (replaces disallowed '@' with '_at_')."""
    return name.replace("@", "_at_")


def flatten_params(params: dict[str, Any], prefix: str = "") -> dict[str, str]:
    """Flatten nested dicts into string MLflow params (max 500 chars per value)."""
    out: dict[str, str] = {}
    for k, v in params.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(flatten_params(v, key))
        else:
            out[key] = str(v)[:500]
    return out
