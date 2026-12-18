"""ONNX export entrypoint for PyTorch detector checkpoints (DGX + smoke mode)."""

from __future__ import annotations

import argparse
import importlib
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import onnx
import yaml

from asfalto.export.model_card import ModelCardSpec, build_model_card, write_model_card

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OnnxExportOptions:
    """Configuration for exporting a PyTorch `nn.Module` to ONNX."""

    input_size: tuple[int, int]
    input_name: str = "images"
    output_names: list[str] | None = None
    opset: int = 17


def export_torch_module(
    model: Any,
    out_onnx: Path,
    options: OnnxExportOptions,
) -> Path:
    """Export an eval-mode PyTorch `nn.Module` to static-shape ONNX and verify graph integrity."""
    torch = importlib.import_module("torch")
    out_onnx.parent.mkdir(parents=True, exist_ok=True)
    model.eval()
    h, w = options.input_size
    dummy = torch.randn(1, 3, h, w, dtype=torch.float32)
    export_kwargs: dict[str, Any] = {
        "input_names": [options.input_name],
        "output_names": options.output_names or ["logits"],
        "opset_version": options.opset,
        "do_constant_folding": True,
    }
    try:
        torch.onnx.export(model, dummy, str(out_onnx), dynamo=False, **export_kwargs)
    except TypeError:
        torch.onnx.export(model, dummy, str(out_onnx), **export_kwargs)
    onnx_model = onnx.load(str(out_onnx))
    onnx.checker.check_model(onnx_model)
    logger.info(
        "Exported ONNX model to %s (opset=%d, size=%s)",
        out_onnx,
        options.opset,
        options.input_size,
    )
    return out_onnx


def _run_smoke_export(out_dir: Path, opset: int) -> None:
    src = Path("tests/fixtures/onnx/detector/model.onnx")
    dst = out_dir / "model.onnx"
    shutil.copy2(src, dst)
    card = build_model_card(
        dst,
        ModelCardSpec(
            name="asfalto-detector",
            task="detection",
            family="canonical",
            version="0.1.0-smoke",
            license_spdx="Apache-2.0",
            weights_origin="provisional-local-smoke",
            classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
            input_size=(384, 640),
            opset=opset,
            precision="fp32",
            metrics={"val_map50": 0.0},
            dataset_manifest_sha256="0" * 64,
        ),
    )
    write_model_card(card, out_dir / "model_card.json")
    logger.info("Smoke export completed in %s", out_dir)


def main() -> None:
    """CLI entrypoint for ONNX export."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Export model to ONNX + model_card.json.")
    parser.add_argument("--config", type=Path, default=Path("configs/export/onnx.yaml"))
    parser.add_argument("--task", choices=["detection"], default="detection")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true", help="Copy canonical fixture ONNX (no GPU)")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    opset = int(cfg.get("opset", 17))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.smoke:
        _run_smoke_export(args.out_dir, opset)
        return

    raise SystemExit(
        "Full PyTorch checkpoint export runs on the DGX via training scripts "
        "(see scripts/dgx/train_all.sh). Pass --smoke for local fixture verification."
    )


if __name__ == "__main__":
    main()
