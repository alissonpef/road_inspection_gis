"""ONNX model card schema with license and provenance metadata."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .primitives import Strict


class ModelCard(Strict):
    """Metadata accompanying every exported ONNX model bundle."""

    name: str
    task: Literal["detection"]
    family: Literal["rfdetr", "dfine", "yolo_e2e", "canonical"]
    version: str
    license: str
    weights_origin: str
    classes: list[str]
    input_size: tuple[int, int]
    input_name: str = "images"
    normalize_mean: tuple[float, float, float] = (0.485, 0.456, 0.406)
    normalize_std: tuple[float, float, float] = (0.229, 0.224, 0.225)
    resize_mode: Literal["letterbox", "stretch"] = "stretch"
    opset: int = Field(ge=13)
    precision: Literal["fp32", "fp16", "int8"]
    score_threshold: float = Field(default=0.35, ge=0, le=1)
    metrics: dict[str, float]
    dataset_manifest_sha256: str
    git_sha: str
    onnx_sha256: str
