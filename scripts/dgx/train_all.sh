#!/usr/bin/env bash
# Run DGX training + ONNX export + offline bundle generation for Phase 1 (MVP) and Phase 2 (comparisons).
# No services are hosted on the DGX; copy artifacts/bundles/*.tar.zst to your local machine via rsync/scp.
set -euo pipefail

PHASE="${1:-mvp}"

echo "=== Phase 1 (MVP): RF-DETR Small (Apache-2.0) ==="
uv run --extra train python -m asfalto.training.detect_rfdetr --config configs/train/det_rfdetr_s.yaml

if [ "$PHASE" = "all" ]; then
  echo "=== Phase 2 (Comparisons): D-FINE-S and YOLO26s (AGPL isolated) ==="
  echo "Run isolated AGPL baseline separately from third_party/ultralytics/train_yolo26.py"
fi

echo "Bundles written to artifacts/bundles/. Transfer via rsync/scp and import locally with:"
echo "  uv run python -m asfalto.mlops.import_bundle <bundle.tar.zst> --register asfalto-detector --alias challenger"
