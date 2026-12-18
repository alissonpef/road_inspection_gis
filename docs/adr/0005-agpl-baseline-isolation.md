# ADR 0005: AGPL-3.0 Baseline Isolation Outside `src/asfalto`

- **Date:** 2026-12-15
- **Status:** Accepted

## Context

Comparing Apache-2.0 detectors (`RF-DETR`, `D-FINE`) against an `ultralytics` YOLO baseline introduces AGPL-3.0 obligations if Ultralytics code is imported by core Apache-2.0 runtime modules or shipped in production images.

## Decision

Keep all Ultralytics training and ONNX export code isolated under `third_party/ultralytics/` (never declared in `pyproject.toml` and never imported by `src/asfalto/`). Enforce a runtime model license guard in `asfalto.inference.session` (`ALLOWED_MODEL_LICENSES=Apache-2.0,MIT,BSD-3-Clause`, `ALLOW_AGPL=false` by default) and list third-party notices in `THIRD_PARTY_LICENSES.md`.

## Consequences

- Core `asfalto` library, Docker API images, and CI environments remain strictly Apache-2.0/MIT/BSD compatible.
- Benchmark comparisons can still run explicitly in an isolated environment and export standalone ONNX + `model_card.json` artifacts.
