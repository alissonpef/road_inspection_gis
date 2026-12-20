# ADR 0008: Tracked ONNX Detector Weights in `models/detectors/` via Git LFS

- **Date:** 2026-12-20
- **Status:** Accepted

## Context

The repository layout standard treats `models/` as a gitignored runtime directory, and large binary artifacts are normally kept out of Git history. However, `asfalto` ships two exported ONNX road-damage detectors trained on `rdd2022_full` so that clones can reproduce the live inference console and benchmarks without requiring access to the offline DGX training environment:

- `models/detectors/rfdetr_s/model.onnx` (116.24 MB, `Apache-2.0`, SHA-256 `c84fb8d314d9683272c1f337dcc789996fb6adff120a2d2aae6568f77cd559a7`)
- `models/detectors/yolo26s/model.onnx` (36.39 MB, `AGPL-3.0`, SHA-256 `69a28762f1dcdef1c899e23528227b3ecd52009cd9a6c11b4a557d5ea75acbb3`)

Both weights were added in commits `0fe002b` and `93d4323` with Git LFS rules in `.gitattributes` and a narrow `.gitignore` exception (`!/models/detectors/`).

## Decision

1. **Keep `models/detectors/` tracked via Git LFS on `main`** as a deliberate, documented exception to the closed root directory list and `/models/*` ignore rule. All other paths under `models/` (such as runtime caches and variants) remain gitignored.
2. **Enforce strict license disclosure and runtime gating for `yolo26s/model.onnx`:**
   - `yolo26s/model.onnx` is distributed under **AGPL-3.0**, whereas the `asfalto` codebase itself is licensed under **Apache-2.0** and the recommended default detector `rfdetr_s/model.onnx` is **Apache-2.0**.
   - `yolo26s/model_card.json` explicitly tags `"license": "AGPL-3.0"`, and the runtime license guard blocks AGPL-3.0 models by default (`ALLOW_AGPL=false`).
   - `THIRD_PARTY_LICENSES.md`, `MODEL_CARD.md`, and `models/detectors/README.md` prominently disclose the AGPL-3.0 status and SHA-256 checksums of the tracked weights.
3. **Require Git LFS** (`git lfs pull`) to materialize the binary weights locally; standard `git clone` without LFS only checks out lightweight pointer files and does not bloat commit objects.

## Consequences

- Fresh environments can immediately run inference with the recommended Apache-2.0 `rfdetr_s` detector and reproduce academic comparisons against the isolated AGPL-3.0 `yolo26s` baseline.
- Downstream users who redistribute or deploy `yolo26s/model.onnx` must comply with AGPL-3.0 terms; enabling it at runtime requires explicitly setting `ALLOW_AGPL=true` (see [ADR 0005](0005-agpl-baseline-isolation.md)).
- GitHub Actions CI workflows continue to run with `lfs: false` because offline unit tests use compact synthetic fixtures under `tests/fixtures/onnx/`.
