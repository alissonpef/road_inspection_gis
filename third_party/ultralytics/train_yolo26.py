"""Isolated DGX training script for Ultralytics YOLO26s baseline (AGPL-3.0).

Never imported by `src/asfalto/`. Produces an offline `.tar.zst` bundle tagged `license=AGPL-3.0`.
"""

from __future__ import annotations

import argparse
import importlib
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path

from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card
from asfalto.mlops.import_bundle import BundleSpec, create_bundle

logger = logging.getLogger(__name__)


def run_smoke_bundle(out_bundle: Path | None = None) -> Path:
    """Create a provisional AGPL-3.0 smoke bundle locally without installing ultralytics."""
    out_dir = Path("artifacts/runs/det_yolo26s_smoke")
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_dst = out_dir / "model.onnx"
    shutil.copy2(Path("tests/fixtures/onnx/detector/model.onnx"), onnx_dst)

    metrics = {"val_map50": 0.0, "val_map50_95": 0.0, "val_f1@0.5": 0.0, "br_map50_super": 0.0}
    card = build_model_card(
        onnx_dst,
        ModelCardSpec(
            name="asfalto-detector",
            task="detection",
            family="yolo_e2e",
            version="0.1.0-yolo26s-smoke",
            license_spdx="AGPL-3.0",
            weights_origin="provisional-local-smoke (ultralytics yolo26s, AGPL-3.0)",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(640, 640),
            opset=17,
            precision="fp32",
            metrics=metrics,
            dataset_manifest_sha256="0" * 64,
        ),
    )
    card_path = write_model_card(card, out_dir / "model_card.json")
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    bundle_path = out_bundle or Path(
        f"artifacts/bundles/det-yolo26s-smoke-{stamp}-{card.git_sha}.tar.zst"
    )
    return create_bundle(
        bundle_path,
        BundleSpec(
            onnx_path=onnx_dst,
            model_card_path=card_path,
            metrics=metrics,
            params={
                "family": "yolo_e2e",
                "size": "s",
                "epochs": 0,
                "license": "AGPL-3.0",
                "pretrained_weights": "yolo26s.pt",
                "provisional_smoke": True,
            },
            dgx_run_id="local-smoke-yolo26s",
        ),
    )


def main() -> None:
    """CLI entrypoint for isolated YOLO26s training."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Train isolated YOLO26s AGPL-3.0 baseline (DGX).")
    parser.add_argument("--data", type=Path, default=Path("data/processed/rdd2022_mvp/yolo.yaml"))
    parser.add_argument("--weights", default="yolo26s.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--out-bundle", type=Path, default=None)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    if args.smoke:
        bundle = run_smoke_bundle(args.out_bundle)
        logger.info("YOLO26s AGPL-3.0 smoke bundle ready: %s", bundle)
        return

    yolo_cls = importlib.import_module("ultralytics").YOLO
    model = yolo_cls(args.weights)
    model.train(
        data=str(args.data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        seed=42,
        fliplr=0.5,
        flipud=0.0,
    )
    onnx_exported = Path(model.export(format="onnx", imgsz=args.imgsz, opset=17, simplify=True))
    logger.info("Exported YOLO26s ONNX to %s", onnx_exported)


if __name__ == "__main__":
    main()
