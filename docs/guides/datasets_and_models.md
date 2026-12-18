# Datasets and Models Guide

## Supported Datasets & Licenses

| Dataset | Source Registry Key | Upstream License | Notes |
| --- | --- | --- | --- |
| RDD2022 (`Japan`, `India`, `Czech`, `United_States`, `China_MotorBike`) | `configs/sources.yaml` | CC BY-SA 4.0 | Public `train/` split only (no labels published for `test/`); custom 80/10/10 pHash split (`seed=42`) |
| BR-DNIT | `configs/sources.yaml` | CC BY 4.0 | Binary masks converted to superclass COCO bounding boxes (`crack`, `pothole`) via `asfalto.data.convert_br_dnit` |
| Mapillary Street Imagery (runtime ingestion) | API token (`MAPILLARY_TOKEN`) | CC BY-SA 4.0 | Attribution propagated to `/v1/defects` and `/v1/export/*` GeoJSON metadata |

## Reproducible Data Pipeline

Dataset archives and processed outputs live under `data/` (excluded from Git):

```bash
# 1. Inspect available sources or download RDD2022 MVP archives with SHA-256 verification
uv run python -m asfalto.data.download --dataset rdd2022_mvp --dry-run
uv run python -m asfalto.data.download --dataset rdd2022_mvp

# 2. Convert VOC XML annotations to canonical COCO JSON
uv run python -m asfalto.data.convert_rdd --raw-dir data/raw/rdd2022 --out data/processed/rdd2022_mvp/all.json

# 3. Build deterministic anti-leakage 80/10/10 split (64-bit pHash Hamming <= 6, seed=42)
uv run python -m asfalto.data.split --config configs/data/rdd2022_mvp.yaml --coco data/processed/rdd2022_mvp/all.json

# 4. Validate manifest SHA-256 and split counts
uv run python -m asfalto.data.validate --dataset rdd2022_mvp
```

## Model Families & Licensing

- **Default production family:** `rfdetr` (`RF-DETR Small`, Apache-2.0, `configs/train/det_rfdetr_s.yaml`) and `dfine` (`D-FINE-S` COCO weights only, Apache-2.0, `configs/train/det_dfine_s.yaml`).
- **Isolated benchmark baseline:** YOLO (`third_party/ultralytics/`, AGPL-3.0). Blocked at runtime unless `ALLOW_AGPL=true` and `ALLOWED_MODEL_LICENSES` explicitly permits it (`ADR 0005`).
- **EgoBlur anonymization weights (optional):** Placed under `EGOBLUR_MODELS_DIR` (`ego_blur_face.jit`, `ego_blur_lp.jit`); automatically falls back to OpenCV Haar cascades when absent.
- See [MODEL_CARD.md](../../MODEL_CARD.md) and [THIRD_PARTY_LICENSES.md](../../THIRD_PARTY_LICENSES.md) for license terms and runtime verification details.
