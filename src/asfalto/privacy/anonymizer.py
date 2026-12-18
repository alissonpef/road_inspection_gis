"""Frame privacy anonymization: lower road ROI crop and Meta EgoBlur / OpenCV fallback."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from asfalto.config import get_settings

logger = logging.getLogger(__name__)
_MIN_KERNEL = 15
_CASCADE_NAMES = (
    "haarcascade_frontalface_default.xml",
    "haarcascade_russian_plate_number.xml",
)


def apply_roi_crop(bgr_image: NDArray[np.uint8], *, top_ratio: float = 0.5) -> NDArray[np.uint8]:
    """Return a copy containing only the lower portion of the frame (road surface ROI)."""
    if not (0.0 <= top_ratio < 1.0):
        raise ValueError(f"top_ratio must be in [0, 1), got {top_ratio}")
    height = bgr_image.shape[0]
    start_y = round(height * top_ratio)
    return bgr_image[start_y:, :].copy()


def _blur_region(img: NDArray[np.uint8], box: tuple[int, int, int, int]) -> None:
    x1, y1, x2, y2 = box
    height, width = img.shape[:2]
    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(width, x2), min(height, y2)
    if cx2 <= cx1 or cy2 <= cy1:
        return
    roi = img[cy1:cy2, cx1:cx2]
    kw = max(_MIN_KERNEL, ((cx2 - cx1) // 3) | 1)
    kh = max(_MIN_KERNEL, ((cy2 - cy1) // 3) | 1)
    img[cy1:cy2, cx1:cx2] = cv2.GaussianBlur(roi, (kw, kh), 0)


@lru_cache(maxsize=4)
def _load_egoblur_torchscript(resolved_dir: str) -> tuple[Any, ...]:
    """Load EgoBlur face and license-plate TorchScript models if present locally."""
    models_dir = Path(resolved_dir)
    face_pt = models_dir / "ego_blur_face.jit"
    lp_pt = models_dir / "ego_blur_lp.jit"
    if not (face_pt.exists() or lp_pt.exists()):
        return ()

    try:
        import torch  # noqa: PLC0415  # lazy import: torch is optional (--extra train)
    except ImportError as exc:
        logger.warning("PyTorch unavailable for EgoBlur (%s); using OpenCV fallback.", exc)
        return ()

    loaded: list[Any] = []
    for path in (face_pt, lp_pt):
        if not path.exists():
            continue
        try:
            loaded.append(torch.jit.load(str(path), map_location="cpu").eval())
        except (OSError, RuntimeError) as exc:
            logger.warning("Could not load EgoBlur weights %s (%s); skipping.", path.name, exc)
    return tuple(loaded)


def _opencv_face_and_plate_boxes(bgr: NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
    """Offline OpenCV Haar-cascade fallback when EgoBlur TorchScript weights are absent."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    cv_data = getattr(cv2, "data", None)
    cascades_root = getattr(cv_data, "haarcascades", None)
    if not cascades_root:
        return []

    data_dir = Path(str(cascades_root))
    cascade_cls = getattr(cv2, "CascadeClassifier", None)
    if cascade_cls is None:
        return []

    boxes: list[tuple[int, int, int, int]] = []
    for cascade_name in _CASCADE_NAMES:
        cascade_path = data_dir / cascade_name
        if not cascade_path.exists():
            continue
        clf = cascade_cls(str(cascade_path))
        found = clf.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(20, 20))
        for x, y, w, h in found:
            boxes.append((int(x), int(y), int(x + w), int(y + h)))
    return boxes


def _collect_model_boxes(
    model: Any,
    tensor: Any,
    score_threshold: float,
) -> list[tuple[int, int, int, int]]:
    dets, _labels, scores = model(tensor)
    return [
        (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
        for box, sc in zip(dets.tolist(), scores.tolist(), strict=False)
        if float(sc) >= score_threshold
    ]


def _egoblur_torchscript_boxes(
    models: tuple[Any, ...],
    bgr: NDArray[np.uint8],
    score_threshold: float,
) -> list[tuple[int, int, int, int]]:
    import torch  # noqa: PLC0415  # lazy import: torch is optional (--extra train)

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    tensor = torch.from_numpy(np.transpose(rgb, (2, 0, 1)))
    boxes: list[tuple[int, int, int, int]] = []
    with torch.no_grad():
        for model in models:
            boxes.extend(_collect_model_boxes(model, tensor, score_threshold))
    return boxes


def blur_faces_and_plates(
    bgr_image: NDArray[np.uint8],
    *,
    models_dir: Path | None = None,
    score_threshold: float = 0.5,
) -> tuple[NDArray[np.uint8], bool]:
    """Anonymize faces and license plates before persistence (RF-20 / RNF-10)."""
    target_dir = models_dir or get_settings().egoblur_models_dir
    out = bgr_image.copy()
    models = _load_egoblur_torchscript(str(target_dir.resolve()))
    boxes = (
        _egoblur_torchscript_boxes(models, out, score_threshold)
        if models
        else _opencv_face_and_plate_boxes(out)
    )
    for box in boxes:
        _blur_region(out, box)
    return out, True


def apply_privacy_transform(
    bgr_image: NDArray[np.uint8],
    *,
    mode: str,
    top_ratio: float = 0.5,
    egoblur_dir: Path | None = None,
) -> tuple[NDArray[np.uint8], bool]:
    """Apply configured privacy transformation before frame persistence."""
    if mode == "roi_crop":
        return apply_roi_crop(bgr_image, top_ratio=top_ratio), False
    if mode == "egoblur":
        return blur_faces_and_plates(bgr_image, models_dir=egoblur_dir)
    return bgr_image, False
