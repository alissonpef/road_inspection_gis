"""ModelCard builder with automatic ONNX SHA-256 and git SHA metadata."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from asfalto.schemas.model_card import ModelCard

_GIT_SHORT_LEN = 7


@dataclass(frozen=True)
class ModelCardSpec:
    """Metadata specification used to build a `ModelCard` for an exported ONNX binary."""

    name: str
    task: Literal["detection"]
    family: Literal["rfdetr", "dfine", "yolo_e2e", "canonical"]
    version: str
    license_spdx: str
    weights_origin: str
    classes: list[str]
    input_size: tuple[int, int]
    opset: int
    precision: Literal["fp32", "fp16", "int8"]
    metrics: dict[str, float]
    dataset_manifest_sha256: str
    score_threshold: float = 0.35
    input_name: str = "images"
    git_sha: str | None = None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def current_git_sha() -> str:
    """Return short current git SHA by reading `.git/HEAD`, or `'unknown'` if unavailable."""
    git_dir = Path(".git")
    head_path = git_dir / "HEAD"
    if not head_path.is_file():
        return "unknown"
    try:
        head = head_path.read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref_path = git_dir / head[5:].strip()
            if ref_path.is_file():
                return ref_path.read_text(encoding="utf-8").strip()[:_GIT_SHORT_LEN] or "unknown"
            return "unknown"
        return head[:_GIT_SHORT_LEN] or "unknown"
    except OSError:
        return "unknown"


def build_model_card(onnx_path: Path, spec: ModelCardSpec) -> ModelCard:
    """Construct a validated `ModelCard` for an exported ONNX binary."""
    return ModelCard(
        name=spec.name,
        task=spec.task,
        family=spec.family,
        version=spec.version,
        license=spec.license_spdx,
        weights_origin=spec.weights_origin,
        classes=spec.classes,
        input_size=spec.input_size,
        input_name=spec.input_name,
        opset=spec.opset,
        precision=spec.precision,
        score_threshold=spec.score_threshold,
        metrics=spec.metrics,
        dataset_manifest_sha256=spec.dataset_manifest_sha256,
        git_sha=spec.git_sha or current_git_sha(),
        onnx_sha256=_sha256_file(onnx_path),
    )


def write_model_card(card: ModelCard, path: Path) -> Path:
    """Serialize `ModelCard` to pretty-printed JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(card.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8",
    )
    return path
