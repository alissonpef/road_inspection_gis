"""Visual overlay renderer for bounding-box detections."""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray

from asfalto.schemas.inference import Detection
from asfalto.schemas.primitives import DefectClass

CLASS_COLORS_BGR: dict[DefectClass, tuple[int, int, int]] = {
    DefectClass.POTHOLE: (32, 32, 235),
    DefectClass.CRACK_ALLIGATOR: (0, 140, 255),
    DefectClass.CRACK_LONGITUDINAL: (0, 215, 255),
    DefectClass.CRACK_TRANSVERSE: (230, 190, 40),
    DefectClass.PATCH: (210, 80, 190),
}


def render_overlay(
    bgr_image: NDArray[np.uint8],
    detections: list[Detection],
) -> NDArray[np.uint8]:
    """Draw labeled bounding boxes onto a copy of `bgr_image`."""
    canvas = bgr_image.copy()
    h, w = canvas.shape[:2]

    for det in detections:
        x1 = round(det.bbox.x1 * w)
        y1 = round(det.bbox.y1 * h)
        x2 = round(det.bbox.x2 * w)
        y2 = round(det.bbox.y2 * h)
        color = CLASS_COLORS_BGR.get(det.cls, (255, 255, 255))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        label = f"{det.cls.value} {det.score:.2f} [{det.severity.value}]"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
        ty = max(th + 6, y1)
        cv2.rectangle(canvas, (x1, ty - th - 6), (x1 + tw + 6, ty), color, -1)
        cv2.putText(
            canvas,
            label,
            (x1 + 3, ty - 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (20, 20, 20),
            1,
            cv2.LINE_AA,
        )

    return canvas
