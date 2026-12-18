"""Train D-FINE-S (Apache-2.0, COCO weights only -- NO Obj365) on RDD2022."""

from __future__ import annotations

import argparse
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card
from asfalto.mlops.import_bundle import BundleSpec, create_bundle

logger = logging.getLogger(__name__)


def run_smoke_bundle(cfg: dict[str, Any], out_bundle: Path | None = None) -> Path:
    """Create a provisional local smoke bundle for D-FINE-S comparison pipeline tests."""
    out_dir = Path(cfg.get("output_dir", "artifacts/runs/det_dfine_s_smoke"))
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_dst = out_dir / "model.onnx"
    shutil.copy2(Path("tests/fixtures/onnx/detector/model.onnx"), onnx_dst)

    metrics = {"val_map50": 0.0, "val_map50_95": 0.0, "val_f1@0.5": 0.0, "br_map50_super": 0.0}
    card = build_model_card(
        onnx_dst,
        ModelCardSpec(
            name=str(cfg["model"]["name"]),
            task="detection",
            family="dfine",
            version="0.1.0-dfine-smoke",
            license_spdx="Apache-2.0",
            weights_origin="provisional-local-smoke (dfine_s_coco, no obj365)",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(384, 640),
            opset=17,
            precision="fp32",
            metrics=metrics,
            dataset_manifest_sha256="0" * 64,
        ),
    )
    card_path = write_model_card(card, out_dir / "model_card.json")
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    bundle_path = out_bundle or Path(
        f"artifacts/bundles/det-dfine-smoke-{stamp}-{card.git_sha}.tar.zst"
    )
    return create_bundle(
        bundle_path,
        BundleSpec(
            onnx_path=onnx_dst,
            model_card_path=card_path,
            metrics=metrics,
            params={
                "family": "dfine",
                "size": cfg["model"]["size"],
                "epochs": 0,
                "license": "Apache-2.0",
                "pretrained_weights": cfg["model"]["pretrained_weights"],
                "provisional_smoke": True,
            },
            dgx_run_id="local-smoke-dfine",
        ),
    )


def main() -> None:
    """CLI entrypoint for D-FINE training / smoke bundle generation."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Train D-FINE-S detector (DGX) or run CPU smoke.")
    parser.add_argument("--config", type=Path, default=Path("configs/train/det_dfine_s.yaml"))
    parser.add_argument("--out-bundle", type=Path, default=None)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if "obj365" in str(cfg["model"].get("pretrained_weights", "")).lower():
        raise SystemExit("Forbidden Obj365 weights detected in config.")

    if args.smoke:
        bundle = run_smoke_bundle(cfg, args.out_bundle)
        logger.info("D-FINE smoke bundle ready: %s", bundle)
        return

    raise SystemExit(
        "Full D-FINE-S training runs on DGX using upstream Peterande/D-FINE COCO checkpoint "
        "followed by ONNX export and bundle packaging (see scripts/dgx/train_all.sh)."
    )


if __name__ == "__main__":
    main()
