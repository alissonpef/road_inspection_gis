"""Generate Markdown comparison tables from MLflow experiments."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

from asfalto.mlops.tracking import configure_mlflow

logger = logging.getLogger(__name__)
_REPORT_COLS = [
    "Run",
    "Family",
    "License",
    "val_map50",
    "val_map50_95",
    "val_f1@0.5",
    "br_map50_super",
    "Origin",
]


def _format_metric(metrics_map: dict[str, float], key: str) -> str:
    val = metrics_map.get(key)
    if val is None and "@" in key:
        val = metrics_map.get(key.replace("@", "_at_"))
    return f"{val:.4f}" if val is not None else "-"


def _format_run_row(run: Any) -> str:
    tags = run.data.tags
    params = run.data.params
    metrics = run.data.metrics
    row = [
        tags.get("mlflow.runName", run.info.run_id[:8]),
        tags.get("family", params.get("family", "-")),
        tags.get("license", params.get("license", "-")),
        _format_metric(metrics, "val_map50"),
        _format_metric(metrics, "val_map50_95"),
        _format_metric(metrics, "val_f1@0.5"),
        _format_metric(metrics, "br_map50_super"),
        tags.get("origin", "local"),
    ]
    return "| " + " | ".join(row) + " |"


def generate_experiment_report(
    experiment_name: str,
    out_path: Path,
    *,
    tracking_uri: str | None = None,
) -> Path:
    """Query MLflow runs for `experiment_name` and write a Markdown comparison table."""
    client = configure_mlflow(tracking_uri)
    exp = client.get_experiment_by_name(experiment_name)
    if exp is None:
        raise ValueError(f"MLflow experiment not found: {experiment_name}")

    runs = client.search_runs(
        experiment_ids=[exp.experiment_id],
        order_by=["attributes.start_time DESC"],
        max_results=50,
    )
    lines = [
        f"# Comparison Report -- `{experiment_name}`",
        "",
        "| " + " | ".join(_REPORT_COLS) + " |",
        "| " + " | ".join("---" for _ in _REPORT_COLS) + " |",
        *[_format_run_row(r) for r in runs],
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Wrote comparison report with %d runs to %s", len(runs), out_path)
    return out_path


def main() -> None:
    """CLI entrypoint for Markdown comparison report export."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Export MLflow experiment comparison to Markdown.")
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tracking-uri", default=None)
    args = parser.parse_args()
    generate_experiment_report(args.experiment, args.out, tracking_uri=args.tracking_uri)


if __name__ == "__main__":
    main()
