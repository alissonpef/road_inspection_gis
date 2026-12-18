"""MLflow Model Registry CLI and loader helpers (PRD Section 5.9, A1.2, A2.1)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import mlflow

from asfalto.mlops.tracking import configure_mlflow
from asfalto.schemas.model_card import ModelCard

logger = logging.getLogger(__name__)


def promote_model(
    model_name: str,
    *,
    version: str,
    alias: str = "champion",
    tracking_uri: str | None = None,
) -> dict[str, str]:
    """Assign an alias (default `champion`) to a registered model version."""
    client = configure_mlflow(tracking_uri)
    mv = client.get_model_version(model_name, str(version))
    client.set_registered_model_alias(model_name, alias, str(version))
    license_val = mv.tags.get("license", "unknown")
    logger.info("Promoted %s v%s to @%s (license=%s)", model_name, version, alias, license_val)
    return {"name": model_name, "version": str(version), "alias": alias, "license": license_val}


def show_model(
    model_name: str,
    *,
    alias: str = "champion",
    tracking_uri: str | None = None,
) -> dict[str, Any]:
    """Fetch metadata for `models:/<model_name>@<alias>`."""
    client = configure_mlflow(tracking_uri)
    mv = client.get_model_version_by_alias(model_name, alias)
    tags = dict(mv.tags or {})
    return {
        "name": model_name,
        "version": str(mv.version),
        "alias": alias,
        "run_id": mv.run_id,
        "license": tags.get("license", "unknown"),
        "family": tags.get("family", "unknown"),
        "precision": tags.get("precision", "fp32"),
        "source": mv.source,
    }


def download_registered_model(
    model_name: str,
    *,
    alias: str = "champion",
    cache_dir: Path = Path("models/cache"),
    tracking_uri: str | None = None,
) -> tuple[Path, Path, ModelCard]:
    """Download `model.onnx` and `model_card.json` for `models:/<name>@<alias>` into cache."""
    info = show_model(model_name, alias=alias, tracking_uri=tracking_uri)
    version = info["version"]
    target_dir = cache_dir / model_name / version
    onnx_path = target_dir / "model.onnx"
    card_path = target_dir / "model_card.json"

    if not (onnx_path.exists() and card_path.exists()):
        target_dir.mkdir(parents=True, exist_ok=True)
        artifact_uri = f"runs:/{info['run_id']}/model"
        local_dir = Path(
            mlflow.artifacts.download_artifacts(artifact_uri=artifact_uri, dst_path=str(target_dir))
        )
        # MLflow may nest artifacts under `target_dir/model/`
        if (local_dir / "model.onnx").exists() and local_dir != target_dir:
            (local_dir / "model.onnx").replace(onnx_path)
            (local_dir / "model_card.json").replace(card_path)

    card = ModelCard.model_validate(json.loads(card_path.read_text(encoding="utf-8")))
    return onnx_path, card_path, card


def _handle_promote(args: argparse.Namespace) -> None:
    res = promote_model(
        args.name,
        version=args.version,
        alias=args.alias,
        tracking_uri=args.tracking_uri,
    )
    sys.stdout.write(
        f"name={res['name']} version={res['version']} "
        f"alias={res['alias']} license={res['license']}\n"
    )


def _handle_show(args: argparse.Namespace) -> None:
    model_meta = show_model(args.name, alias=args.alias, tracking_uri=args.tracking_uri)
    sys.stdout.write(
        f"name={model_meta['name']} version={model_meta['version']} alias={model_meta['alias']} "
        f"family={model_meta['family']} license={model_meta['license']} "
        f"run_id={model_meta['run_id']}\n"
    )


def _handle_download(args: argparse.Namespace) -> None:
    onnx_path, _card_path, card = download_registered_model(
        args.name,
        alias=args.alias,
        cache_dir=args.dest,
        tracking_uri=args.tracking_uri,
    )
    sys.stdout.write(f"downloaded={onnx_path} version={card.version} license={card.license}\n")


def main() -> None:
    """CLI entrypoint for managing MLflow registered models."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Manage MLflow registered models and aliases.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_promote = sub.add_parser("promote", help="Set alias on a model version")
    p_promote.add_argument("name")
    p_promote.add_argument("--version", required=True)
    p_promote.add_argument("--alias", default="champion")
    p_promote.add_argument("--tracking-uri", default=None)

    p_show = sub.add_parser("show", help="Show model version metadata for an alias")
    p_show.add_argument("name")
    p_show.add_argument("--alias", default="champion")
    p_show.add_argument("--tracking-uri", default=None)

    p_dl = sub.add_parser("download", help="Download registered model artifacts to local cache")
    p_dl.add_argument("name")
    p_dl.add_argument("--alias", default="champion")
    p_dl.add_argument("--dest", type=Path, default=Path("models/cache"))
    p_dl.add_argument("--tracking-uri", default=None)

    args = parser.parse_args()
    handlers = {"promote": _handle_promote, "show": _handle_show, "download": _handle_download}
    handlers[args.cmd](args)


if __name__ == "__main__":
    main()
