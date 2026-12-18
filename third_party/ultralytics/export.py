"""Export a trained Ultralytics YOLO26s checkpoint to ONNX with an AGPL-3.0 ModelCard."""

from __future__ import annotations

import argparse
import importlib
from pathlib import Path

from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card


def main() -> None:
    """CLI entrypoint for isolated YOLO26s ONNX export."""
    parser = argparse.ArgumentParser(description="Export YOLO26s .pt checkpoint to ONNX.")
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    yolo_cls = importlib.import_module("ultralytics").YOLO
    args.out_dir.mkdir(parents=True, exist_ok=True)
    model = yolo_cls(str(args.weights))
    exported = Path(model.export(format="onnx", imgsz=args.imgsz, opset=17, simplify=True))
    dst = args.out_dir / "model.onnx"
    exported.replace(dst)
    card = build_model_card(
        dst,
        ModelCardSpec(
            name="asfalto-detector",
            task="detection",
            family="yolo_e2e",
            version="0.1.0-yolo26s",
            license_spdx="AGPL-3.0",
            weights_origin=f"ultralytics:{args.weights.name}",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(args.imgsz, args.imgsz),
            opset=17,
            precision="fp32",
            metrics={"val_map50": 0.0},
            dataset_manifest_sha256="0" * 64,
        ),
    )
    write_model_card(card, args.out_dir / "model_card.json")


if __name__ == "__main__":
    main()
