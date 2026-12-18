"""Unit tests for the model license guard (RNF-11)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest

from asfalto.inference.session import (
    LicenseViolationError,
    OrtSessionConfig,
    check_model_license,
    create_ort_session,
)
from asfalto.schemas.model_card import ModelCard


def _make_card(
    license_spdx: str,
    family: Literal["rfdetr", "dfine", "yolo_e2e", "canonical"] = "canonical",
) -> ModelCard:
    return ModelCard(
        name="asfalto-detector",
        task="detection",
        family=family,
        version="1.0.0",
        license=license_spdx,
        weights_origin="test",
        classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
        input_size=(384, 640),
        opset=17,
        precision="fp32",
        metrics={"val_map50": 0.5},
        dataset_manifest_sha256="0" * 64,
        git_sha="abc1234",
        onnx_sha256="",
    )


def test_model_license_guard_blocks_agpl(fixtures_dir: Path) -> None:
    """Loader must refuse AGPL-3.0 models by default and allow only when ALLOW_AGPL=true."""
    agpl_card = _make_card("AGPL-3.0", family="yolo_e2e")
    onnx_path = fixtures_dir / "onnx" / "detector" / "model.onnx"

    with pytest.raises(LicenseViolationError):
        create_ort_session(
            onnx_path,
            agpl_card,
            OrtSessionConfig(allow_agpl=False, verify_checksum=False),
        )

    # Non-commercial research licenses must also be blocked
    nc_card = _make_card("NVIDIA-Source-Code-License-NC", family="canonical")
    with pytest.raises(LicenseViolationError):
        check_model_license(nc_card, allow_agpl=True)

    # Apache-2.0 succeeds cleanly
    apache_card = _make_card("Apache-2.0", family="canonical")
    check_model_license(apache_card, allow_agpl=False)

    # Explicit opt-in allows AGPL-3.0
    check_model_license(agpl_card, allow_agpl=True)
