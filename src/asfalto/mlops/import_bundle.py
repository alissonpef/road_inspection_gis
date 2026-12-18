"""Offline DGX -> local `.tar.zst` bundle creation, SHA-256 verification, and MLflow import."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import shutil
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mlflow
import zstandard as zstd
from mlflow.exceptions import MlflowException

from asfalto.mlops.tracking import (
    configure_mlflow,
    ensure_experiment,
    flatten_params,
    sanitize_metric_name,
)
from asfalto.schemas.model_card import ModelCard

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BundleSpec:
    """Artifacts and metadata packaged into an offline `.tar.zst` bundle."""

    onnx_path: Path
    model_card_path: Path
    metrics: dict[str, float]
    params: dict[str, Any]
    eval_dir: Path | None = None
    split_manifest_path: Path | None = None
    dgx_run_id: str = "local-smoke"


@dataclass(frozen=True)
class BundleImportOptions:
    """Target MLflow registration options when importing an offline bundle."""

    register_name: str
    alias: str = "challenger"
    experiment: str | None = None
    tracking_uri: str | None = None
    origin: str = "dgx"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_bundle(out_bundle_path: Path, spec: BundleSpec) -> Path:
    """Package ONNX weights, model card, metrics, params, eval, and SHA256SUMS into .tar.zst."""
    ModelCard.model_validate(json.loads(spec.model_card_path.read_text(encoding="utf-8")))

    with tempfile.TemporaryDirectory(prefix="asfalto_bundle_") as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy2(spec.onnx_path, stage / "model.onnx")
        shutil.copy2(spec.model_card_path, stage / "model_card.json")
        (stage / "metrics.json").write_text(
            json.dumps(spec.metrics, indent=2) + "\n", encoding="utf-8"
        )
        full_params = dict(spec.params)
        full_params.setdefault("dgx_run_id", spec.dgx_run_id)
        (stage / "params.json").write_text(
            json.dumps(full_params, indent=2) + "\n", encoding="utf-8"
        )
        if spec.eval_dir is not None and spec.eval_dir.exists():
            shutil.copytree(spec.eval_dir, stage / "eval", dirs_exist_ok=True)
        if spec.split_manifest_path is not None and spec.split_manifest_path.exists():
            shutil.copy2(spec.split_manifest_path, stage / "split_manifest.json")

        files = sorted(p for p in stage.rglob("*") if p.is_file())
        checksums = [f"{_sha256_file(f)}  {f.relative_to(stage).as_posix()}" for f in files]
        (stage / "SHA256SUMS").write_text("\n".join(checksums) + "\n", encoding="utf-8")

        out_bundle_path.parent.mkdir(parents=True, exist_ok=True)
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w") as tf:
            for fpath in sorted(p for p in stage.rglob("*") if p.is_file()):
                tf.add(fpath, arcname=fpath.relative_to(stage).as_posix())
        compressed = zstd.ZstdCompressor(level=3).compress(tar_buf.getvalue())
        out_bundle_path.write_bytes(compressed)

    logger.info("Created offline bundle %s (%.1f KB)", out_bundle_path, len(compressed) / 1024.0)
    return out_bundle_path


def extract_bundle(bundle_path: Path, dest_dir: Path) -> Path:
    """Decompress a `.tar.zst` bundle safely into `dest_dir`."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    raw_tar = zstd.ZstdDecompressor().decompress(bundle_path.read_bytes())
    resolved_dest = dest_dir.resolve()
    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
        for member in tf.getmembers():
            member_path = (resolved_dest / member.name).resolve()
            if not member_path.is_relative_to(resolved_dest):
                raise ValueError(f"Unsafe path in bundle archive: {member.name}")
        tf.extractall(dest_dir, filter="data")
    return dest_dir


def verify_bundle(bundle_dir: Path) -> ModelCard:
    """Verify `SHA256SUMS` checksums and validate `model_card.json` in an extracted bundle."""
    sums_path = bundle_dir / "SHA256SUMS"
    if not sums_path.exists():
        raise FileNotFoundError(f"Bundle missing SHA256SUMS: {bundle_dir}")

    for raw_line in sums_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        expected_hash, rel_path = line.split(None, 1)
        target = bundle_dir / rel_path.strip()
        if not target.exists():
            raise FileNotFoundError(f"Bundle file listed in SHA256SUMS missing: {rel_path}")
        actual_hash = _sha256_file(target)
        if actual_hash != expected_hash:
            raise ValueError(
                f"Checksum mismatch for {rel_path}: expected={expected_hash}, actual={actual_hash}"
            )

    card_path = bundle_dir / "model_card.json"
    if not card_path.exists():
        raise FileNotFoundError(f"Bundle missing model_card.json: {bundle_dir}")
    return ModelCard.model_validate(json.loads(card_path.read_text(encoding="utf-8")))


def _log_bundle_run(
    stage: Path,
    card: ModelCard,
    exp_id: str,
    origin: str,
) -> str:
    metrics = json.loads((stage / "metrics.json").read_text(encoding="utf-8"))
    params = json.loads((stage / "params.json").read_text(encoding="utf-8"))
    dgx_run_id = str(params.get("dgx_run_id", "unknown"))
    with mlflow.start_run(
        experiment_id=exp_id,
        run_name=f"{card.family}-{card.version}",
        tags={
            "origin": origin,
            "dgx_run_id": dgx_run_id,
            "license": card.license,
            "family": card.family,
            "task": card.task,
            "precision": card.precision,
        },
    ) as run:
        run_id = str(run.info.run_id)
        log_params = flatten_params(params)
        log_params.setdefault("family", card.family)
        log_params.setdefault("license", card.license)
        log_params.setdefault("dataset_manifest_sha256", card.dataset_manifest_sha256)
        log_params.setdefault("git_sha", card.git_sha)
        log_params.setdefault("pretrained_weights", card.weights_origin)
        mlflow.log_params(log_params)
        numeric_metrics = {
            sanitize_metric_name(str(k)): float(v)
            for k, v in metrics.items()
            if isinstance(v, int | float)
        }
        if numeric_metrics:
            mlflow.log_metrics(numeric_metrics)
        mlflow.log_artifact(str(stage / "model.onnx"), artifact_path="model")
        mlflow.log_artifact(str(stage / "model_card.json"), artifact_path="model")
        if (stage / "split_manifest.json").exists():
            mlflow.log_artifact(str(stage / "split_manifest.json"), artifact_path="data")
        if (stage / "eval").exists():
            mlflow.log_artifacts(str(stage / "eval"), artifact_path="eval")
    return run_id


def import_bundle(bundle_path: Path, options: BundleImportOptions) -> tuple[str, str]:
    """Verify an offline `.tar.zst` bundle, log it to MLflow, register a model version."""
    with tempfile.TemporaryDirectory(prefix="asfalto_import_") as tmp:
        stage = extract_bundle(bundle_path, Path(tmp))
        card = verify_bundle(stage)
        exp_name = options.experiment or "asfalto-detection"
        client = configure_mlflow(options.tracking_uri)
        exp_id = ensure_experiment(exp_name, tracking_uri=options.tracking_uri)
        run_id = _log_bundle_run(stage, card, exp_id, options.origin)

        try:
            client.get_registered_model(options.register_name)
        except MlflowException:
            client.create_registered_model(options.register_name)

        mv = client.create_model_version(
            name=options.register_name,
            source=f"runs:/{run_id}/model",
            run_id=run_id,
            tags={
                "license": card.license,
                "family": card.family,
                "precision": card.precision,
                "version": card.version,
                "origin": options.origin,
            },
        )
        if options.alias:
            client.set_registered_model_alias(options.register_name, options.alias, mv.version)

        logger.info(
            "Imported bundle %s -> %s v%s (alias=%s, license=%s, run_id=%s)",
            bundle_path.name,
            options.register_name,
            mv.version,
            options.alias,
            card.license,
            run_id,
        )
        return run_id, str(mv.version)


def main() -> None:
    """CLI entrypoint for importing offline training bundles."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Import an offline .tar.zst bundle into MLflow.")
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--register", required=True, help="Registered model name in MLflow")
    parser.add_argument("--alias", default="challenger")
    parser.add_argument("--experiment", default=None)
    parser.add_argument("--tracking-uri", default=None)
    parser.add_argument("--origin", default="dgx")
    args = parser.parse_args()

    run_id, version = import_bundle(
        args.bundle,
        BundleImportOptions(
            register_name=args.register,
            alias=args.alias,
            experiment=args.experiment,
            tracking_uri=args.tracking_uri,
            origin=args.origin,
        ),
    )
    sys.stdout.write(
        f"registered={args.register} version={version} alias={args.alias} run_id={run_id}\n"
    )


if __name__ == "__main__":
    main()
