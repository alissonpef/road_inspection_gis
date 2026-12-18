"""Detection evaluation metrics and MLflow comparison reports."""

from .detection import DetectionSample, evaluate_detections

__all__ = ["DetectionSample", "evaluate_detections"]
