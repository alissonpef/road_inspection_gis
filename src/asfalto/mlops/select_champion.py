"""Select and promote champion model by license + latency <= 2000 ms + metric."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass

from asfalto.config import get_settings
from asfalto.mlops.registry import promote_model
from asfalto.mlops.tracking import configure_mlflow

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CandidateModel:
    """Candidate registered model version eligible for champion selection."""

    version: str
    license: str
    score: float
    p95_ms: float


def choose_champion(
    candidates: list[CandidateModel],
    *,
    allowed_licenses: set[str],
    max_p95_ms: float = 2000.0,
) -> CandidateModel:
    """Pick highest score among allowed licenses with p95_ms <= max_p95_ms."""
    eligible = [c for c in candidates if c.license in allowed_licenses and c.p95_ms <= max_p95_ms]
    if not eligible:
        raise ValueError(
            f"No eligible candidate matches allowed_licenses={sorted(allowed_licenses)} "
            f"and p95_ms <= {max_p95_ms}."
        )
    return max(eligible, key=lambda c: (c.score, -c.p95_ms))


def select_and_promote(
    model_name: str,
    *,
    metric_key: str = "val_map50",
    max_p95_ms: float = 2000.0,
    tracking_uri: str | None = None,
) -> CandidateModel:
    """Inspect MLflow registered versions for `model_name` and promote winner to `@champion`."""
    settings = get_settings()
    client = configure_mlflow(tracking_uri)
    versions = client.search_model_versions(f"name='{model_name}'")
    candidates: list[CandidateModel] = []
    for mv in versions:
        if not mv.run_id:
            continue
        lic = str((mv.tags or {}).get("license", "unknown"))
        run = client.get_run(mv.run_id)
        score = float(run.data.metrics.get(metric_key, 0.0))
        p95 = float(run.data.metrics.get("p95_ms", 100.0))
        candidates.append(
            CandidateModel(version=str(mv.version), license=lic, score=score, p95_ms=p95)
        )

    winner = choose_champion(
        candidates,
        allowed_licenses=settings.allowed_licenses_set,
        max_p95_ms=max_p95_ms,
    )
    promote_model(model_name, version=winner.version, alias="champion", tracking_uri=tracking_uri)
    return winner


def main() -> None:
    """CLI entrypoint for champion model selection."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Select & promote champion model by PRD rule.")
    parser.add_argument("name")
    parser.add_argument("--metric", default="val_map50")
    parser.add_argument("--max-p95-ms", type=float, default=2000.0)
    parser.add_argument("--tracking-uri", default=None)
    args = parser.parse_args()

    winner = select_and_promote(
        args.name,
        metric_key=args.metric,
        max_p95_ms=args.max_p95_ms,
        tracking_uri=args.tracking_uri,
    )
    sys.stdout.write(
        f"champion={args.name} version={winner.version} "
        f"license={winner.license} score={winner.score} p95_ms={winner.p95_ms}\n"
    )


if __name__ == "__main__":
    main()
