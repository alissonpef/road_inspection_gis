# Model Card — `asfalto-detector`

## Overview
- **Model ID:** `asfalto-detector`
- **Task:** Monocular road pavement damage object detection (`detection`)
- **Primary Architecture:** RF-DETR Small (Apache-2.0); comparative Apache-2.0 baseline D-FINE-S (COCO pretrained weights only)
- **Inference Format:** Static-shape ONNX (opset 17), CPU-first via ONNX Runtime (`fp32` / optional `int8` dynamic quantization)

## Canonical Classes
1. `crack_longitudinal` (super-class: `crack`, RDD2022 `D00`)
2. `crack_transverse` (super-class: `crack`, RDD2022 `D10`)
3. `crack_alligator` (super-class: `crack`, RDD2022 `D20`)
4. `pothole` (super-class: `pothole`, RDD2022 `D40`)

*(Class `patch` is defined in `configs/classes.yaml` with `enabled: false` until >= 300 licensed training instances are available.)*

## Intended Use & Limitations
- **Intended use:** Screening and prioritizing road pavement maintenance from dashcam/smartphone imagery with Human-in-the-Loop (HITL) review.
- **Not a standard PCI replacement:** The Pavement Health Index (`ISP`, 0–100) is a proprietary visual density metric and does **not** replace ASTM D6433 PCI or DNIT IGG field surveys.
- **No 3D metric depth:** Monocular detections do not measure pothole depth or crack width in millimeters.
- **License guard:** Every exported `model_card.json` embeds SPDX license metadata and SHA-256 checksum; AGPL-3.0 models are blocked at runtime unless `ALLOW_AGPL=true`.

## Benchmarks
See [docs/benchmarks/det_comparison.md](docs/benchmarks/det_comparison.md) for current MLflow comparison metrics.
