"""PyTorch vs ONNX Runtime numerical and metric parity checks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class ParityResult:
    """Summary of numerical parity comparison between reference and ONNX Runtime outputs."""

    max_abs_diff: float
    mean_abs_diff: float
    passed: bool
    tolerance: float


def check_array_parity(
    ref_outputs: list[NDArray[np.float32]],
    ort_outputs: list[NDArray[np.float32]],
    *,
    max_abs_tol: float = 1e-3,
) -> ParityResult:
    """Verify elementwise parity across all output tensors."""
    if len(ref_outputs) != len(ort_outputs):
        raise ValueError(f"Output count mismatch: {len(ref_outputs)} vs {len(ort_outputs)}")
    diffs: list[NDArray[np.float64]] = []
    for ref, ort in zip(ref_outputs, ort_outputs, strict=True):
        diff = np.abs(np.asarray(ref, dtype=np.float64) - np.asarray(ort, dtype=np.float64))
        diffs.append(diff.reshape(-1))
    all_diffs = np.concatenate(diffs) if diffs else np.array([0.0], dtype=np.float64)
    max_abs = float(np.max(all_diffs))
    mean_abs = float(np.mean(all_diffs))
    return ParityResult(
        max_abs_diff=max_abs,
        mean_abs_diff=mean_abs,
        passed=max_abs <= max_abs_tol,
        tolerance=max_abs_tol,
    )
