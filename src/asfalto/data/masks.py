"""Bounding-box extraction from source annotations for BR-DNIT."""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray


def mask_to_bboxes(
    binary_mask: NDArray[np.uint8],
    *,
    is_crack: bool = False,
    min_area_ratio: float = 0.0005,
    crack_dilation_kernel: int = 5,
) -> list[tuple[int, int, int, int, int]]:
    """Extract COCO bboxes `(x, y, w, h, area)` from a binary mask via connected components."""
    mask = (binary_mask > 0).astype(np.uint8)
    h, w = mask.shape[:2]
    min_area_px = h * w * min_area_ratio

    work = mask
    if is_crack and crack_dilation_kernel > 1:
        kernel = np.ones((crack_dilation_kernel, crack_dilation_kernel), dtype=np.uint8)
        work = np.asarray(cv2.dilate(work, kernel, iterations=1), dtype=np.uint8)

    num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(work, connectivity=8)
    bboxes: list[tuple[int, int, int, int, int]] = []
    for label_idx in range(1, num_labels):
        x = int(stats[label_idx, cv2.CC_STAT_LEFT])
        y = int(stats[label_idx, cv2.CC_STAT_TOP])
        bw = int(stats[label_idx, cv2.CC_STAT_WIDTH])
        bh = int(stats[label_idx, cv2.CC_STAT_HEIGHT])
        area = int(stats[label_idx, cv2.CC_STAT_AREA])
        if area < min_area_px or bw <= 0 or bh <= 0:
            continue
        bboxes.append((x, y, bw, bh, area))
    return bboxes
