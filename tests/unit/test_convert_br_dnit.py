"""Unit tests for BR-DNIT mask merging and connected-components bbox extraction."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from asfalto.data.classmap import load_class_map
from asfalto.data.convert_br_dnit import convert_br_dnit_dataset
from asfalto.data.masks import mask_to_bboxes


def test_br_mask_to_bbox_connected_components() -> None:
    """Connected components extract bboxes, join crack fragments, and drop tiny noise."""
    mask = np.zeros((200, 320), dtype=np.uint8)
    # Two nearby vertical crack segments separated by 3 px (joined by 5x5 dilation)
    cv2.line(mask, (60, 100), (60, 130), 255, 2)
    cv2.line(mask, (60, 133), (60, 165), 255, 2)
    # 1-pixel noise (< 0.05% of 64,000 = 32 px) -> must be discarded
    mask[5, 5] = 255

    boxes = mask_to_bboxes(mask, is_crack=True, min_area_ratio=0.0005, crack_dilation_kernel=5)
    assert len(boxes) == 1
    x, _y, bw, bh, _area = boxes[0]
    assert x <= 60 <= x + bw
    assert bh >= 60  # merged height spans both segments


def test_convert_br_dnit_sample(fixtures_dir: Path, configs_dir: Path, tmp_path: Path) -> None:
    """End-to-end BR-DNIT conversion produces class-index PNGs and super-class COCO JSON."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    out_dir = tmp_path / "br_dnit"
    coco, file_index = convert_br_dnit_dataset(
        fixtures_dir / "br_dnit_sample",
        out_dir,
        class_map=cmap,
    )
    assert len(coco["images"]) == 3
    assert len(file_index) == 3
    # Each of the 3 sample images has 2 crack components + 1 pothole = 9 super-class bboxes
    assert len(coco["annotations"]) == 9
    assert {ann["category_id"] for ann in coco["annotations"]} == {0, 1}
