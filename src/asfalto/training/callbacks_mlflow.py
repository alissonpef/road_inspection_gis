"""Lightweight MLflow metric/artifact callback for DGX training runs."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import mlflow

from asfalto.mlops.tracking import (
    configure_mlflow,
    ensure_experiment,
    flatten_params,
    sanitize_metric_name,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MlflowTrainConfig:
    """Configuration for logging a training run to MLflow."""

    experiment: str
    run_name: str
    params: dict[str, Any]
    tags: dict[str, str] = field(default_factory=dict)
    tracking_uri: str | None = None
    enabled: bool = True


class MlflowTrainLogger:
    """Context manager logging training params, epoch metrics, and artifacts when enabled."""

    def __init__(self, config: MlflowTrainConfig) -> None:
        self.config = config
        self._run: Any = None
        self.run_id: str = "offline"

    def __enter__(self) -> MlflowTrainLogger:
        if not self.config.enabled:
            return self
        configure_mlflow(self.config.tracking_uri)
        exp_id = ensure_experiment(self.config.experiment, tracking_uri=self.config.tracking_uri)
        self._run = mlflow.start_run(
            experiment_id=exp_id,
            run_name=self.config.run_name,
            tags=self.config.tags,
        )
        self.run_id = str(self._run.info.run_id)
        mlflow.log_params(flatten_params(self.config.params))
        return self

    def log_metrics(self, metrics: dict[str, float], step: int | None = None) -> None:
        """Log sanitized training metrics to MLflow when enabled."""
        if not self.config.enabled:
            return
        mlflow.log_metrics({sanitize_metric_name(k): v for k, v in metrics.items()}, step=step)

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        if self._run is not None:
            mlflow.end_run()
