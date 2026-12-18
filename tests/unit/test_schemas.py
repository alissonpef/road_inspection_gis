"""Unit tests for Pydantic v2 domain schemas (PRD Section 5.4)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from asfalto.schemas import (
    BBox,
    DefectClass,
    Detection,
    Feature,
    FeatureCollection,
    FrameUploadMeta,
    GeoJSONMetadata,
    GeoPoint,
    GeoSource,
    InspectionCreate,
    ModelCard,
    PointGeometry,
    PredictResponse,
    QualityReport,
    ReviewDecision,
    Severity,
    SuperClass,
)


def test_bbox_rejects_degenerate() -> None:
    """BBox must reject x2 <= x1 or y2 <= y1 and out-of-bounds coordinates."""
    with pytest.raises(ValidationError):
        BBox(x1=0.5, y1=0.2, x2=0.5, y2=0.8)
    with pytest.raises(ValidationError):
        BBox(x1=0.6, y1=0.2, x2=0.4, y2=0.8)
    with pytest.raises(ValidationError):
        BBox(x1=0.1, y1=0.7, x2=0.9, y2=0.7)
    with pytest.raises(ValidationError):
        BBox(x1=-0.1, y1=0.1, x2=0.5, y2=0.5)

    valid = BBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9)
    assert valid.x2 > valid.x1
    assert valid.y2 > valid.y1


def test_review_relabel_requires_new_cls() -> None:
    """ReviewDecision requires new_cls if and only if action == 'relabel'."""
    with pytest.raises(ValidationError):
        ReviewDecision(action="relabel", reviewer="qa")
    with pytest.raises(ValidationError):
        ReviewDecision(action="accept", new_cls=DefectClass.POTHOLE, reviewer="qa")
    with pytest.raises(ValidationError):
        ReviewDecision(action="reject", new_cls=DefectClass.POTHOLE, reviewer="qa")

    ok_relabel = ReviewDecision(
        action="relabel", new_cls=DefectClass.POTHOLE, reviewer="qa", comment="clear pothole"
    )
    assert ok_relabel.new_cls == DefectClass.POTHOLE
    ok_accept = ReviewDecision(action="accept", reviewer="qa")
    assert ok_accept.new_cls is None


def test_strict_forbids_extra_fields() -> None:
    """All Strict schemas reject unexpected keys."""
    with pytest.raises(ValidationError):
        InspectionCreate.model_validate({"name": "demo", "source": "smartphone", "unknown": "nope"})
    with pytest.raises(ValidationError):
        InspectionCreate.model_validate({"name": "demo", "source": "drone"})


def test_model_card_and_predict_response() -> None:
    """ModelCard and PredictResponse serialize cleanly with valid fields."""
    card = ModelCard(
        name="asfalto-detector",
        task="detection",
        family="canonical",
        version="0.1.0",
        license="Apache-2.0",
        weights_origin="synthetic-fixture",
        classes=["crack_longitudinal", "crack_transverse", "crack_alligator", "pothole"],
        input_size=(384, 640),
        opset=17,
        precision="fp32",
        metrics={"val_map50": 0.55},
        dataset_manifest_sha256="0" * 64,
        git_sha="deadbee",
        onnx_sha256="1" * 64,
    )
    assert card.license == "Apache-2.0"

    resp = PredictResponse(
        image_width=640,
        image_height=384,
        quality=QualityReport(
            blur_laplacian_var=120.0,
            brightness_mean=110.0,
            saturated_ratio=0.01,
            is_usable=True,
        ),
        detections=[
            Detection(
                cls=DefectClass.POTHOLE,
                super_cls=SuperClass.POTHOLE,
                score=0.91,
                bbox=BBox(x1=0.2, y1=0.5, x2=0.4, y2=0.7),
                severity=Severity.HIGH,
            )
        ],
        model_versions={"detector": "asfalto-detector/1"},
        timings_ms={"quality": 2.0, "detector": 12.0, "total": 14.0},
    )
    assert len(resp.detections) == 1


def test_geopoint_and_geojson_contract() -> None:
    """GeoPoint bounds and RFC 7946 FeatureCollection structure work."""
    pt = GeoPoint(lat=-23.5505, lon=-46.6333, heading_deg=90.0)
    assert pt.lat < 0
    with pytest.raises(ValidationError):
        GeoPoint(lat=95.0, lon=0.0)
    with pytest.raises(ValidationError):
        GeoPoint(lat=0.0, lon=0.0, heading_deg=360.0)

    fc = FeatureCollection(
        metadata=GeoJSONMetadata(generated_at="2026-12-14T00:00:00Z"),
        features=[
            Feature(
                id="f-1",
                geometry=PointGeometry(coordinates=(-46.6333, -23.5505)),
                properties={"kind": "defect", "cls": "pothole"},
            )
        ],
    )
    assert fc.type == "FeatureCollection"
    meta = FrameUploadMeta(lat=-23.55, lon=-46.63, geo_source=GeoSource.MANUAL)
    assert meta.geo_source == GeoSource.MANUAL
