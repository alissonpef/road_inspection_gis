"""Detector output adapters translating family-specific ONNX outputs to RawDet."""

from .base import DetectorAdapter, RawDet
from .canonical import CanonicalAdapter
from .dfine import DFineAdapter
from .rfdetr import RfDetrAdapter
from .yolo_e2e import YoloE2EAdapter

ADAPTERS: dict[str, type[DetectorAdapter]] = {
    "canonical": CanonicalAdapter,
    "rfdetr": RfDetrAdapter,
    "dfine": DFineAdapter,
    "yolo_e2e": YoloE2EAdapter,
}


def get_detector_adapter(family: str) -> DetectorAdapter:
    """Instantiate the adapter registered for a detector model family."""
    cls = ADAPTERS.get(family)
    if cls is None:
        raise ValueError(f"Unsupported detector family '{family}'. Known: {sorted(ADAPTERS)}")
    return cls()


__all__ = [
    "ADAPTERS",
    "CanonicalAdapter",
    "DFineAdapter",
    "DetectorAdapter",
    "RawDet",
    "RfDetrAdapter",
    "YoloE2EAdapter",
    "get_detector_adapter",
]
