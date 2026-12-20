"""End-to-end inference pipeline: quality -> detection -> severity."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
import yaml
from numpy.typing import NDArray

from asfalto.data.classmap import DEFAULT_CLASSES_CONFIG, ClassMap, load_class_map
from asfalto.inference.adapters import RawDet, get_detector_adapter
from asfalto.inference.session import OrtSessionConfig, create_ort_session, load_model_card
from asfalto.quality.blur import QualityConfig, assess_quality, load_quality_config
from asfalto.schemas.inference import Detection, PredictResponse
from asfalto.schemas.model_card import ModelCard
from asfalto.schemas.primitives import BBox, DefectClass, QualityReport, Severity, SuperClass

DEFAULT_SEVERITY_CONFIG = Path("configs/severity.yaml")


@dataclass(frozen=True)
class SeverityConfig:
    """Normalized bbox area thresholds for severity classification per defect class."""

    thresholds: dict[str, tuple[float, float]]
    factors: dict[str, float]


@dataclass(frozen=True)
class LocalPipelineOptions:
    """Configuration options for loading a local ONNX inference pipeline."""

    allowed_licenses: set[str] | None = None
    allow_agpl: bool = False
    ort_threads: int = 4
    skip_unusable: bool = True
    configs_dir: Path = Path("configs")
    providers: list[str] | None = None


def load_severity_config(path: Path | str = DEFAULT_SEVERITY_CONFIG) -> SeverityConfig:
    """Load severity thresholds from YAML."""
    config_path = Path(path)
    if not config_path.exists():
        return SeverityConfig(
            thresholds={
                "pothole": (0.005, 0.02),
                "crack_alligator": (0.02, 0.08),
                "crack_longitudinal": (0.01, 0.04),
                "crack_transverse": (0.01, 0.04),
                "patch": (0.02, 0.08),
            },
            factors={"low": 1.0, "medium": 1.5, "high": 2.0},
        )
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    thresholds = {
        str(k): (float(v["medium_min"]), float(v["high_min"]))
        for k, v in data.get("thresholds", {}).items()
    }
    factors = {str(k): float(v) for k, v in data.get("factors", {}).items()}
    return SeverityConfig(thresholds=thresholds, factors=factors)


def classify_severity(
    cls: DefectClass | str,
    bbox: BBox,
    config: SeverityConfig | None = None,
) -> Severity:
    """Classify defect severity from normalized bounding box area."""
    cfg = config or load_severity_config()
    cls_name = cls.value if isinstance(cls, DefectClass) else str(cls)
    med_min, high_min = cfg.thresholds.get(cls_name, (0.01, 0.04))
    area = round((bbox.x2 - bbox.x1) * (bbox.y2 - bbox.y1), 10)
    if area >= high_min:
        return Severity.HIGH
    if area >= med_min:
        return Severity.MEDIUM
    return Severity.LOW


class OnnxDetector:
    """Runs detection ONNX session through its family adapter."""

    def __init__(self, session: ort.InferenceSession, card: ModelCard) -> None:
        self.session = session
        self.card = card
        self.adapter = get_detector_adapter(card.family)
        session_inputs = [i.name for i in session.get_inputs()]
        self._input_name = (
            card.input_name
            if card.input_name and card.input_name in session_inputs
            else session_inputs[0]
        )
        self._output_names = [o.name for o in session.get_outputs()]

    def predict(
        self,
        bgr_image: NDArray[np.uint8],
        *,
        score_threshold: float | None = None,
    ) -> list[RawDet]:
        """Run detector ONNX model and return normalized `RawDet` list."""
        thresh = self.card.score_threshold if score_threshold is None else score_threshold
        tensor = self.adapter.preprocess(bgr_image, self.card)
        raw = self.session.run(self._output_names, {self._input_name: tensor})
        out_map = dict(zip(self._output_names, raw, strict=False))
        return self.adapter.postprocess(out_map, self.card, score_threshold=thresh)


class InferencePipeline:
    """Checks image quality and classifies detected defects by severity."""

    def __init__(
        self,
        detector: OnnxDetector,
        *,
        class_map: ClassMap | None = None,
        quality_config: QualityConfig | None = None,
        severity_config: SeverityConfig | None = None,
        skip_unusable: bool = True,
    ) -> None:
        self.detector = detector
        self.class_map = class_map or load_class_map(DEFAULT_CLASSES_CONFIG)
        self.quality_config = quality_config or load_quality_config()
        self.severity_config = severity_config or load_severity_config()
        self.skip_unusable = skip_unusable

    @property
    def loaded_cards(self) -> list[ModelCard]:
        """Return model cards for all loaded models."""
        return [self.detector.card]

    @property
    def model_versions(self) -> dict[str, str]:
        """Return `{role: '<name>/<version>'}` dictionary for loaded models."""
        card = self.detector.card
        return {"detector": f"{card.name}/{card.version}"}

    def _map_detections(self, raw_dets: list[RawDet]) -> list[Detection]:
        detections: list[Detection] = []
        for raw in raw_dets:
            cls_name = self.detector.card.classes[raw.cls_idx]
            try:
                defect_cls = DefectClass(cls_name)
            except ValueError:
                continue
            super_name = self.class_map.super_class_of(defect_cls.value)
            bbox = BBox(x1=raw.x1, y1=raw.y1, x2=raw.x2, y2=raw.y2)
            detections.append(
                Detection(
                    cls=defect_cls,
                    super_cls=SuperClass(super_name),
                    score=round(raw.score, 6),
                    bbox=bbox,
                    severity=classify_severity(defect_cls, bbox, self.severity_config),
                )
            )
        return detections

    def _build_response(
        self,
        size: tuple[int, int],
        quality: QualityReport,
        detections: list[Detection],
        timings: tuple[float, float, float],
    ) -> PredictResponse:
        h, w = size
        t_quality, t_det, total_ms = timings
        return PredictResponse(
            image_width=w,
            image_height=h,
            quality=quality,
            detections=detections,
            model_versions=self.model_versions,
            timings_ms={
                "quality": round(t_quality, 3),
                "detector": round(t_det, 3),
                "total": round(total_ms, 3),
            },
        )

    def predict(
        self,
        bgr_image: NDArray[np.uint8],
        *,
        score_threshold: float | None = None,
    ) -> PredictResponse:
        """Run image quality checks and return bounding-box detections."""
        t0 = time.perf_counter()
        h, w = bgr_image.shape[:2]

        tq0 = time.perf_counter()
        quality = assess_quality(bgr_image, self.quality_config)
        t_quality = (time.perf_counter() - tq0) * 1000.0

        if not quality.is_usable and self.skip_unusable:
            total_ms = (time.perf_counter() - t0) * 1000.0
            return self._build_response((h, w), quality, [], (t_quality, 0.0, total_ms))

        td0 = time.perf_counter()
        raw_dets = self.detector.predict(bgr_image, score_threshold=score_threshold)
        t_det = (time.perf_counter() - td0) * 1000.0
        detections = self._map_detections(raw_dets)
        total_ms = (time.perf_counter() - t0) * 1000.0
        return self._build_response((h, w), quality, detections, (t_quality, t_det, total_ms))


def _resolve_local_model(models_dir: Path) -> tuple[Path, Path]:
    sub_onnx = models_dir / "detector" / "model.onnx"
    sub_card = models_dir / "detector" / "model_card.json"
    if sub_onnx.exists() and sub_card.exists():
        return sub_onnx, sub_card
    flat_onnx = models_dir / "dummy_detector.onnx"
    flat_card = models_dir / "model_card.json"
    if flat_onnx.exists() and flat_card.exists():
        return flat_onnx, flat_card
    raise FileNotFoundError(
        f"Could not find local detector ONNX model and model_card.json under {models_dir}"
    )


def load_local_pipeline(
    models_dir: Path,
    options: LocalPipelineOptions | None = None,
) -> InferencePipeline:
    """Load the detector from a local directory with license guard."""
    opts = options or LocalPipelineOptions()
    det_onnx, det_card_path = _resolve_local_model(models_dir)
    det_card = load_model_card(det_card_path)
    det_session = create_ort_session(
        det_onnx,
        det_card,
        OrtSessionConfig(
            allowed_licenses=opts.allowed_licenses,
            allow_agpl=opts.allow_agpl,
            ort_threads=opts.ort_threads,
            providers=opts.providers,
        ),
    )
    detector = OnnxDetector(det_session, det_card)

    return InferencePipeline(
        detector=detector,
        class_map=load_class_map(opts.configs_dir / "classes.yaml"),
        quality_config=load_quality_config(opts.configs_dir / "quality.yaml"),
        severity_config=load_severity_config(opts.configs_dir / "severity.yaml"),
        skip_unusable=opts.skip_unusable,
    )
