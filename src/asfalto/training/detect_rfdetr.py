"""Train RF-DETR Small (Apache-2.0) on RDD2022 and package an offline `.tar.zst` bundle."""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card
from asfalto.mlops.import_bundle import BundleSpec, create_bundle

logger = logging.getLogger(__name__)


def _read_manifest_sha(manifest_path: Path) -> str:
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return str(data.get("manifest_sha256", "0" * 64))
    return "0" * 64


def run_smoke_bundle(cfg: dict[str, Any], out_bundle: Path | None = None) -> Path:
    """Create a provisional smoke bundle locally on CPU without requiring PyTorch/GPU."""
    out_dir = Path(cfg.get("output_dir", "artifacts/runs/det_rfdetr_s_smoke"))
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_dst = out_dir / "model.onnx"
    shutil.copy2(Path("tests/fixtures/onnx/detector/model.onnx"), onnx_dst)

    metrics = {
        "val_map50": 0.0,
        "val_map50_95": 0.0,
        "val_f1@0.5": 0.0,
        "br_map50_super": 0.0,
        "br_f1_super": 0.0,
    }
    card = build_model_card(
        onnx_dst,
        ModelCardSpec(
            name=str(cfg["model"]["name"]),
            task="detection",
            family="canonical",
            version="0.1.0-smoke",
            license_spdx="Apache-2.0",
            weights_origin="provisional-local-smoke (replace with DGX rfdetr-small run)",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(384, 640),
            opset=17,
            precision="fp32",
            score_threshold=0.35,
            metrics=metrics,
            dataset_manifest_sha256=_read_manifest_sha(Path(cfg["data"]["split_manifest"])),
        ),
    )
    card_path = write_model_card(card, out_dir / "model_card.json")
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    bundle_path = out_bundle or Path(
        f"artifacts/bundles/det-rfdetr-smoke-{stamp}-{card.git_sha}.tar.zst"
    )
    params = {
        "family": "canonical",
        "target_family": cfg["model"]["family"],
        "size": cfg["model"]["size"],
        "epochs": 0,
        "batch": cfg["training"]["batch_size"],
        "lr": cfg["training"]["lr"],
        "img_size": cfg["model"]["img_size"],
        "seed": cfg["training"]["seed"],
        "license": "Apache-2.0",
        "pretrained_weights": card.weights_origin,
        "dataset_manifest_sha256": card.dataset_manifest_sha256,
        "git_sha": card.git_sha,
        "provisional_smoke": True,
    }
    return create_bundle(
        bundle_path,
        BundleSpec(
            onnx_path=onnx_dst,
            model_card_path=card_path,
            metrics=metrics,
            params=params,
            dgx_run_id="local-smoke-rfdetr",
        ),
    )


def _link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        return
    try:
        dst.symlink_to(src.resolve())
    except OSError:
        shutil.copy2(src, dst)


def _materialize_split(raw_root: Path, coco_path: Path, split_dir: Path, split_name: str) -> None:
    split_dir.mkdir(parents=True, exist_ok=True)
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    for img in coco.get("images", []):
        rel = str(img["file_name"])
        base = Path(rel).name
        country = str(img.get("country") or rel.split("/", maxsplit=1)[0])
        candidates = [
            raw_root / rel,
            raw_root / country / "train" / "images" / base,
            coco_path.parent / rel,
        ]
        src = next((c for c in candidates if c.exists()), None)
        if src is None:
            raise FileNotFoundError(f"Missing image for RF-DETR split '{split_name}': {rel}")
        _link_or_copy(src, split_dir / base)
        img["file_name"] = base
    (split_dir / "_annotations.coco.json").write_text(json.dumps(coco), encoding="utf-8")


def prepare_rfdetr_dataset_dir(data_cfg: dict[str, Any], work_dir: Path) -> Path:
    """Materialize a Roboflow-style `{train,valid,test}/_annotations.coco.json` tree."""
    rf_dir = work_dir / "rfdetr_dataset"
    split_map = {
        "train": Path(data_cfg["train_coco"]),
        "valid": Path(data_cfg["val_coco"]),
        "test": Path(data_cfg["test_coco"]),
    }
    raw_root = Path(data_cfg.get("raw_dir", "data/raw/rdd2022"))
    for split_name, coco_path in split_map.items():
        if coco_path.exists():
            _materialize_split(raw_root, coco_path, rf_dir / split_name, split_name)
    return rf_dir


def _export_rfdetr_onnx(
    rfdetr_cls: Any,
    dataset_dir: Path,
    out_dir: Path,
    cfg: dict[str, Any],
) -> Path:
    train_cfg = cfg["training"]
    model = rfdetr_cls()
    model.train(
        dataset_dir=str(dataset_dir),
        epochs=int(train_cfg["epochs"]),
        batch_size=int(train_cfg["batch_size"]),
        lr=float(train_cfg["lr"]),
        output_dir=str(out_dir),
    )
    model.export(output_dir=str(out_dir))
    onnx_candidates = list(out_dir.glob("*.onnx"))
    if not onnx_candidates:
        raise FileNotFoundError(f"RF-DETR export did not produce an .onnx file in {out_dir}")
    onnx_path = out_dir / "model.onnx"
    if onnx_candidates[0] != onnx_path:
        shutil.copy2(onnx_candidates[0], onnx_path)
    return onnx_path


def run_dgx_training(cfg: dict[str, Any], out_bundle: Path | None = None) -> Path:
    """Execute RF-DETR Small fine-tuning and ONNX export on NVIDIA DGX (`--extra train`)."""
    try:
        rfdetr_mod = importlib.import_module("rfdetr")
    except ImportError as exc:
        raise RuntimeError(
            "rfdetr[onnx] is required for DGX training. Install with `uv sync --extra train` "
            "or pass `--smoke` for local CPU verification."
        ) from exc

    out_dir = Path(cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    train_cfg, data_cfg = cfg["training"], cfg["data"]
    dataset_dir = prepare_rfdetr_dataset_dir(data_cfg, out_dir)
    onnx_path = _export_rfdetr_onnx(rfdetr_mod.RFDETRSmall, dataset_dir, out_dir, cfg)

    metrics_file = out_dir / "metrics.json"
    metrics = (
        json.loads(metrics_file.read_text(encoding="utf-8"))
        if metrics_file.exists()
        else {"val_map50": 0.0, "val_f1@0.5": 0.0}
    )
    img_size = int(cfg["model"]["img_size"])
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    card = build_model_card(
        onnx_path,
        ModelCardSpec(
            name=str(cfg["model"]["name"]),
            task="detection",
            family="rfdetr",
            version=f"0.1.0-{stamp}",
            license_spdx=str(cfg["model"]["license"]),
            weights_origin=(
                f"{cfg['model']['pretrained_weights']} -> "
                f"{Path(data_cfg['train_coco']).parent.name}"
            ),
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(img_size, img_size),
            opset=17,
            precision="fp32",
            metrics=metrics,
            dataset_manifest_sha256=_read_manifest_sha(Path(data_cfg["split_manifest"])),
        ),
    )
    card_path = write_model_card(card, out_dir / "model_card.json")
    bundle_path = out_bundle or Path(
        f"artifacts/bundles/det-rfdetr-s-{stamp}-{card.git_sha}.tar.zst"
    )
    return create_bundle(
        bundle_path,
        BundleSpec(
            onnx_path=onnx_path,
            model_card_path=card_path,
            metrics=metrics,
            params={
                "family": "rfdetr",
                "size": cfg["model"]["size"],
                "epochs": train_cfg["epochs"],
                "batch": train_cfg["batch_size"],
                "lr": train_cfg["lr"],
                "img_size": img_size,
                "seed": train_cfg["seed"],
                "license": card.license,
                "pretrained_weights": card.weights_origin,
                "dataset_manifest_sha256": card.dataset_manifest_sha256,
                "git_sha": card.git_sha,
            },
            split_manifest_path=Path(data_cfg["split_manifest"]),
            dgx_run_id=f"dgx-rfdetr-{stamp}",
        ),
    )


def main() -> None:
    """CLI entrypoint for RF-DETR training."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Train RF-DETR detector (DGX) or run CPU smoke.")
    parser.add_argument("--config", type=Path, default=Path("configs/train/det_rfdetr_s.yaml"))
    parser.add_argument("--out-bundle", type=Path, default=None)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    bundle = (
        run_smoke_bundle(cfg, args.out_bundle)
        if args.smoke
        else run_dgx_training(cfg, args.out_bundle)
    )
    logger.info("RF-DETR bundle ready: %s", bundle)


if __name__ == "__main__":
    main()
