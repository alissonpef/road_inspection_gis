# Trained Object Detection Models (Bounding Box)

This directory stores the exported ONNX bounding-box road damage detectors trained on `rdd2022_full` and tracked via **Git LFS**.

> [!IMPORTANT]
> Run `git lfs pull` after cloning to download the actual `.onnx` weights.

## Available Models

| Directory | Family | Weights Origin | Input Size | Precision | Size | License | ONNX SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [`rfdetr_s/`](rfdetr_s/) | `rfdetr` | `rf-detr-small-coco -> rdd2022_full` | `512x512` | `fp32` (opset 17) | 116.24 MB | **Apache-2.0** | `c84fb8d314d9683272c1f337dcc789996fb6adff120a2d2aae6568f77cd559a7` |
| [`yolo26s/`](yolo26s/) | `yolo_e2e` | `yolo26s.pt -> rdd2022_full` | `640x640` | `fp32` (opset 17) | 36.39 MB | **AGPL-3.0** | `69a28762f1dcdef1c899e23528227b3ecd52009cd9a6c11b4a557d5ea75acbb3` |

Both models predict the 4 canonical classes defined in [`configs/classes.yaml`](../../configs/classes.yaml):
`crack_longitudinal` (`D00`), `crack_transverse` (`D10`), `crack_alligator` (`D20`), and `pothole` (`D40`).

## License Warning

> [!WARNING]
> **`yolo26s` is licensed under AGPL-3.0** (not Apache-2.0). By default, the runtime license guard blocks AGPL models (`ALLOW_AGPL=false`). Only enable `ALLOW_AGPL=true` if your use case complies with AGPL-3.0 terms. See [`THIRD_PARTY_LICENSES.md`](../../THIRD_PARTY_LICENSES.md) and [ADR 0005](../../docs/adr/0005-agpl-baseline-isolation.md).

## Usage

Point `MODELS_DIR` in `.env` to a detector folder:

```bash
# Recommended Apache-2.0 detector
MODELS_DIR=./models/detectors/rfdetr_s
```

To expose both detectors in the `Testar Imagem` selector, set `MODELS_VARIANTS_DIR=./models` (so `detectors/rfdetr_s` and `detectors/yolo26s` are discovered automatically).
