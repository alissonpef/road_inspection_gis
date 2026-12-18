"""ONNX Runtime FP16 and INT8 quantization helpers."""

from __future__ import annotations

import argparse
import importlib
import logging
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import onnx
from numpy.typing import NDArray
from onnxruntime.quantization import (
    CalibrationDataReader,
    QuantFormat,
    QuantType,
    quantize_dynamic,
    quantize_static,
)

logger = logging.getLogger(__name__)


class ImageFolderCalibrationReader(CalibrationDataReader):  # type: ignore[misc]
    """Feeds preprocessed calibration images into ONNX Runtime static INT8 quantization."""

    def __init__(
        self,
        image_paths: list[Path],
        *,
        input_name: str = "images",
        input_size: tuple[int, int] = (512, 832),
        mean: tuple[float, float, float] = (0.485, 0.456, 0.406),
        std: tuple[float, float, float] = (0.229, 0.224, 0.225),
    ) -> None:
        self._paths = list(image_paths)
        self._idx = 0
        self._input_name = input_name
        self._input_size = input_size
        self._mean = np.array(mean, dtype=np.float32).reshape((1, 1, 3))
        self._std = np.array(std, dtype=np.float32).reshape((1, 1, 3))

    def get_next(self) -> dict[str, NDArray[np.float32]] | None:
        """Yield the next preprocessed calibration tensor or None when exhausted."""
        while self._idx < len(self._paths):
            path = self._paths[self._idx]
            self._idx += 1
            bgr = cv2.imread(str(path))
            if bgr is None:
                continue
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            h, w = self._input_size
            resized = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_LINEAR)
            arr = (resized.astype(np.float32) / 255.0 - self._mean) / self._std
            tensor = np.expand_dims(np.transpose(arr, (2, 0, 1)), axis=0).astype(np.float32)
            return {self._input_name: tensor}
        return None


def quantize_onnx_dynamic_int8(src_onnx: Path, dst_onnx: Path) -> Path:
    """Apply ORT dynamic INT8 quantization (recommended for transformer detectors)."""
    dst_onnx.parent.mkdir(parents=True, exist_ok=True)
    quantize_dynamic(
        model_input=str(src_onnx),
        model_output=str(dst_onnx),
        weight_type=QuantType.QUInt8,
    )
    logger.info("Quantized (dynamic INT8): %s -> %s", src_onnx.name, dst_onnx.name)
    return dst_onnx


def quantize_onnx_static_int8(
    src_onnx: Path,
    dst_onnx: Path,
    calibration_images: list[Path],
    *,
    input_name: str = "images",
    input_size: tuple[int, int] = (512, 832),
) -> Path:
    """Apply ORT static QDQ INT8 quantization."""
    dst_onnx.parent.mkdir(parents=True, exist_ok=True)
    reader = ImageFolderCalibrationReader(
        calibration_images, input_name=input_name, input_size=input_size
    )
    quantize_static(
        model_input=str(src_onnx),
        model_output=str(dst_onnx),
        calibration_data_reader=reader,
        quant_format=QuantFormat.QDQ,
        weight_type=QuantType.QInt8,
        activation_type=QuantType.QUInt8,
    )
    logger.info("Quantized (static QDQ INT8): %s -> %s", src_onnx.name, dst_onnx.name)
    return dst_onnx


def convert_onnx_fp16(src_onnx: Path, dst_onnx: Path) -> Path:
    """Convert FP32 ONNX graph to FP16 using `onnxconverter_common.float16`."""
    try:
        float16 = importlib.import_module("onnxconverter_common.float16")
    except ImportError as exc:
        raise RuntimeError(
            "onnxconverter-common is required for FP16 conversion (install `--extra train`)."
        ) from exc

    dst_onnx.parent.mkdir(parents=True, exist_ok=True)
    model = onnx.load(str(src_onnx))
    model_fp16: Any = float16.convert_float_to_float16(model, keep_io_types=True)
    onnx.save(model_fp16, str(dst_onnx))
    logger.info("Converted to FP16: %s -> %s", src_onnx.name, dst_onnx.name)
    return dst_onnx


def main() -> None:
    """CLI entrypoint for ONNX quantization and FP16 conversion."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Quantize or convert an ONNX model.")
    parser.add_argument("--src", type=Path, required=True)
    parser.add_argument("--dst", type=Path, required=True)
    parser.add_argument("--mode", choices=["dynamic-int8", "static-int8", "fp16"], required=True)
    parser.add_argument("--calib-dir", type=Path, default=None)
    parser.add_argument("--input-h", type=int, default=512)
    parser.add_argument("--input-w", type=int, default=832)
    args = parser.parse_args()

    if args.mode == "dynamic-int8":
        quantize_onnx_dynamic_int8(args.src, args.dst)
    elif args.mode == "static-int8":
        if args.calib_dir is None:
            raise SystemExit("--calib-dir is required for static-int8")
        imgs = sorted(
            p for p in args.calib_dir.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        )[:100]
        quantize_static_args = (args.src, args.dst, imgs)
        quantize_onnx_static_int8(*quantize_static_args, input_size=(args.input_h, args.input_w))
    elif args.mode == "fp16":
        convert_onnx_fp16(args.src, args.dst)


if __name__ == "__main__":
    main()
