#!/usr/bin/env bash
# Run full Phase 0 data pipeline on NVIDIA DGX (download -> convert -> split -> validate).
set -euo pipefail

echo "=== 1. Download RDD2022 MVP countries (CC BY-SA 4.0) ==="
uv run python -m asfalto.data.download --dataset rdd2022_mvp

echo "=== 2. Convert RDD2022 VOC XML -> canonical COCO ==="
uv run python -m asfalto.data.convert_rdd \
  --raw-dir data/raw/rdd2022 \
  --out data/processed/rdd2022_mvp/all.json \
  --countries Japan India Czech United_States China_MotorBike

echo "=== 3. Anti-leakage pHash split for RDD2022 MVP (seed=42) ==="
uv run python -m asfalto.data.split \
  --config configs/data/rdd2022_mvp.yaml \
  --coco data/processed/rdd2022_mvp/all.json

echo "=== 4. Convert BR-DNIT masks (after placing Mendeley files in data/raw/br_dnit) ==="
uv run python -m asfalto.data.convert_br_dnit \
  --raw-dir data/raw/br_dnit \
  --out-dir data/processed/br_dnit

echo "=== 5. Anti-leakage pHash + contiguous-block split for BR-DNIT (seed=42) ==="
uv run python -m asfalto.data.split \
  --config configs/data/br_dnit.yaml \
  --coco data/processed/br_dnit/annotations_super.json

echo "=== 6. Validate processed datasets and manifests (A0.5) ==="
uv run python -m asfalto.data.validate --dataset rdd2022_mvp
uv run python -m asfalto.data.validate --dataset br_dnit
echo "Phase 0 DGX data pipeline complete."
