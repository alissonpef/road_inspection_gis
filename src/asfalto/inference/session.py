"""ONNX Runtime session factory and model license guard (RNF-11)."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import onnxruntime as ort

from asfalto.schemas.model_card import ModelCard

logger = logging.getLogger(__name__)

AGPL_LICENSES = {"AGPL-3.0", "AGPL-3.0-only", "AGPL-3.0-or-later"}
_SHA256_LEN = 64


@dataclass(frozen=True)
class OrtSessionConfig:
    """Runtime options for ONNX Runtime session creation and license validation."""

    allowed_licenses: set[str] | None = None
    allow_agpl: bool = False
    ort_threads: int = 4
    providers: list[str] | None = None
    verify_checksum: bool = True


class LicenseViolationError(RuntimeError):
    """Raised when attempting to serve a model with a disallowed license (RNF-11)."""


def check_model_license(
    card: ModelCard,
    *,
    allowed_licenses: set[str] | None = None,
    allow_agpl: bool = False,
) -> None:
    """Validate that `card.license` is allowed before loading ONNX weights (RNF-11)."""
    allowed = set(allowed_licenses or {"Apache-2.0", "MIT", "BSD-3-Clause"})
    if allow_agpl:
        allowed |= AGPL_LICENSES
    if card.license not in allowed:
        raise LicenseViolationError(
            f"Refusing to load model '{card.name}' ({card.version}, family={card.family}) "
            f"with disallowed license '{card.license}'. Allowed: {sorted(allowed)}."
        )


def load_model_card(card_path: Path) -> ModelCard:
    """Load and validate a ModelCard JSON file."""
    data = json.loads(card_path.read_text(encoding="utf-8"))
    return ModelCard.model_validate(data)


def verify_onnx_checksum(onnx_path: Path, expected_sha256: str) -> None:
    """Verify ONNX binary SHA-256 against the model card if a valid 64-hex digest is present."""
    if not expected_sha256 or len(expected_sha256) != _SHA256_LEN:
        return
    digest = hashlib.sha256()
    with onnx_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    if actual != expected_sha256:
        raise ValueError(
            f"ONNX checksum mismatch for {onnx_path}: expected={expected_sha256}, actual={actual}"
        )


def create_ort_session(
    onnx_path: Path,
    card: ModelCard,
    config: OrtSessionConfig | None = None,
) -> ort.InferenceSession:
    """Validate license & checksum, then build a configured ONNX Runtime InferenceSession."""
    cfg = config or OrtSessionConfig()
    check_model_license(
        card,
        allowed_licenses=cfg.allowed_licenses,
        allow_agpl=cfg.allow_agpl,
    )
    if not onnx_path.exists():
        raise FileNotFoundError(f"ONNX model not found: {onnx_path}")
    if cfg.verify_checksum:
        verify_onnx_checksum(onnx_path, card.onnx_sha256)

    sess_opts = ort.SessionOptions()
    sess_opts.intra_op_num_threads = max(1, int(cfg.ort_threads))
    sess_opts.inter_op_num_threads = 1
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

    available = ort.get_available_providers()
    if cfg.providers is None:
        chosen = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if "CUDAExecutionProvider" in available
            else ["CPUExecutionProvider"]
        )
    else:
        chosen = [p for p in cfg.providers if p in available] or ["CPUExecutionProvider"]

    logger.info(
        "Loading ONNX session %s (%s v%s, license=%s) with providers=%s threads=%d",
        onnx_path.name,
        card.name,
        card.version,
        card.license,
        chosen,
        cfg.ort_threads,
    )
    return ort.InferenceSession(str(onnx_path), sess_options=sess_opts, providers=chosen)
