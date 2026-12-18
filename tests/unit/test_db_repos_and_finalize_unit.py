"""Offline unit tests for DB query repositories, ONNX export helpers, and synthetic geo."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from shapely.geometry import LineString

from asfalto.db.defects_repo import (
    DefectFilter,
    count_active_defect_observations,
    export_inspection_features,
    get_defect_detail,
    list_pending_review_rows,
    list_reviewed_observations,
    query_defects_bbox,
    query_segments_bbox,
)
from asfalto.db.finalize import (
    FinalizeOptions,
    _merge_cluster_into_defect,
    _persist_clusters,
    _rebuild_trajectory_segments,
    find_defect_within_radius,
)
from asfalto.db.inspections_repo import (
    create_inspection,
    ensure_model_version,
    get_inspection_with_counts,
    next_frame_seq,
)
from asfalto.export.onnx_export import OnnxExportOptions, _run_smoke_export, export_torch_module
from asfalto.geo.dedup import ClusterSummary
from asfalto.geo.exif import _parse_capture_datetime, _rational_to_float, extract_exif_geo
from asfalto.geo.isp import load_isp_config
from asfalto.geo.synthetic import load_route_linestring, sample_route_points
from asfalto.schemas.inspection import InspectionCreate
from asfalto.schemas.model_card import ModelCard
from asfalto.training.detect_dfine import run_smoke_bundle


class _FakeResult:
    def __init__(
        self,
        *,
        mappings_rows: list[dict[str, Any]] | None = None,
        scalars_rows: list[Any] | None = None,
        scalar_val: Any = None,
        tuple_row: Any = None,
    ) -> None:
        self._mappings = mappings_rows or []
        self._scalars = scalars_rows or []
        self._scalar = scalar_val
        self._tuple = tuple_row

    def mappings(self) -> _FakeResult:
        return self

    def all(self) -> list[dict[str, Any]]:
        return self._mappings

    def first(self) -> Any:
        return self._mappings[0] if self._mappings else None

    def scalars(self) -> _FakeResult:
        return self

    def scalar_one(self) -> Any:
        return self._scalar

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def one(self) -> Any:
        return self._tuple if self._tuple is not None else self._mappings[0]


class _FakeRepoSession:
    def __init__(self, results: list[_FakeResult]) -> None:
        self._results = results
        self.added: list[Any] = []
        self.committed = False

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        for obj in objs:
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()
        self.added.extend(objs)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.committed = True

    def refresh(self, _obj: Any) -> None:
        return None

    def get(self, _cls: Any, uid: uuid.UUID) -> Any:
        return SimpleNamespace(id=uid, name="run")

    def execute(self, _stmt: Any, _params: Any = None) -> _FakeResult:
        return self._results.pop(0)


def test_defects_and_inspections_repo_offline(fixtures_dir: Path) -> None:
    """Repository functions execute parameterized SQL cleanly and unpack rows."""
    uid = uuid.uuid4()
    row = {"id": uid, "cls": "pothole"}
    obs_id_1 = uuid.uuid4()
    sess = _FakeRepoSession(
        [
            _FakeResult(mappings_rows=[row]),
            _FakeResult(mappings_rows=[row]),
            _FakeResult(mappings_rows=[{"id": obs_id_1}]),
            _FakeResult(mappings_rows=[row]),
            _FakeResult(mappings_rows=[row]),
            _FakeResult(mappings_rows=[{"id": uuid.uuid4()}]),
            _FakeResult(mappings_rows=[{"attribution": "OSM"}]),
            _FakeResult(mappings_rows=[{"id": uid}]),
            _FakeResult(mappings_rows=[{"id": uid}]),
            _FakeResult(scalar_val=2),
        ]
    )
    cs = cast(Any, sess)
    assert len(query_defects_bbox(cs, DefectFilter(-47, -24, -46, -23))) == 1
    assert get_defect_detail(cs, uid) is not None
    assert len(query_segments_bbox(cs, (-47, -24, -46, -23), inspection_id=uid)) == 1
    assert len(export_inspection_features(cs, uid)[0]) == 1
    assert (
        len(
            list_pending_review_rows(
                cs, limit=10, uncertain_bounds=(0.2, 0.7), cls="pothole", score_range=(0.1, 0.9)
            )
        )
        == 1
    )
    assert len(list_reviewed_observations(cs, since=datetime.now(UTC))) == 1
    now_ts = datetime.now(UTC)
    assert count_active_defect_observations(cs, uid) == 2

    insp_sess = _FakeRepoSession(
        [
            _FakeResult(scalar_val=3),
            _FakeResult(scalar_val=7),
            _FakeResult(scalar_val=4),
            _FakeResult(scalar_val=None),
        ]
    )
    ci = cast(Any, insp_sess)
    assert create_inspection(ci, InspectionCreate(name="test", source="smartphone")).name == "test"
    assert get_inspection_with_counts(ci, uid) == (SimpleNamespace(id=uid, name="run"), 3, 7)
    assert next_frame_seq(ci, uid) == 5
    card = ModelCard.model_validate_json((fixtures_dir / "onnx" / "model_card.json").read_text())
    assert ensure_model_version(ci, card).name == card.name
    assert now_ts.tzinfo is not None


def test_finalize_merge_segments_and_exif(tmp_path: Path, configs_dir: Path) -> None:
    """Finalize cluster merge, trajectory segmentation, EXIF edge cases, and D-FINE smoke bundle."""
    uid = uuid.uuid4()
    obs_id_1 = uuid.uuid4()
    now_ts = datetime.now(UTC)
    defect_obj = SimpleNamespace(
        id=uid,
        n_observations=1,
        max_score=0.5,
        max_severity="low",
        first_seen_at=now_ts,
        last_seen_at=now_ts,
        status="repaired_suspected",
    )
    obs_obj = SimpleNamespace(id=obs_id_1, defect_id=None)
    cs = cast(
        Any,
        _FakeRepoSession(
            [
                _FakeResult(mappings_rows=[{"lon": -46.6501, "lat": -23.5601}]),
                _FakeResult(),
                _FakeResult(),
                _FakeResult(mappings_rows=[]),
                _FakeResult(),
            ]
        ),
    )
    _merge_cluster_into_defect(
        cs,
        cast(Any, defect_obj),
        cast(Any, {obs_id_1: obs_obj}),
        [obs_id_1],
        ClusterSummary(
            indices=[0],
            lat=-23.56,
            lon=-46.65,
            super_cls="pothole",
            cls="pothole",
            max_score=0.9,
            max_severity="high",
            first_seen_at=now_ts,
            last_seen_at=now_ts,
        ),
    )
    assert defect_obj.status == "open" and defect_obj.max_severity == "high"
    assert find_defect_within_radius(cs, super_cls="pothole", lon=-46.65, lat=-23.56) is None
    assert _persist_clusters(cs, [], FinalizeOptions()) == set()

    isp_cfg = load_isp_config(configs_dir / "isp.yaml")
    line = LineString([(-46.6565, -23.5614), (-46.6550, -23.5600)])
    _rebuild_trajectory_segments(cs, uid, line, isp_cfg)
    assert len(cs.added) >= 1

    assert _rational_to_float(5) == 5.0
    assert _rational_to_float("bad") == 0.0
    assert _parse_capture_datetime({36867: b"not-a-date"}) is None
    assert extract_exif_geo(b"not-an-image") == (None, None)

    bundle = run_smoke_bundle(
        {
            "output_dir": str(tmp_path / "dfine"),
            "model": {"name": "dfine-s", "size": "s", "pretrained_weights": "coco"},
        },
        out_bundle=tmp_path / "dfine_smoke.tar.zst",
    )
    assert bundle.exists()


def test_onnx_export_and_synthetic_route_variants(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fixtures_dir: Path
) -> None:
    """ONNX exporter verifies models via onnx.checker; synthetic geo parses all GeoJSON types."""
    smoke_out = tmp_path / "smoke"
    smoke_out.mkdir()
    _run_smoke_export(smoke_out, opset=17)
    assert (smoke_out / "model.onnx").exists()

    sample_bytes = (fixtures_dir / "onnx" / "dummy_detector.onnx").read_bytes()

    def _fake_export(_model: Any, _dummy: Any, out_path: str, **_kw: Any) -> None:
        Path(out_path).write_bytes(sample_bytes)

    class _FakeMod:
        def eval(self) -> None:
            return None

    fake_torch = SimpleNamespace(
        float32="fp32",
        randn=lambda *_a, **_k: "tensor",
        onnx=SimpleNamespace(export=_fake_export),
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    exported = export_torch_module(
        _FakeMod(), tmp_path / "out.onnx", OnnxExportOptions(input_size=(32, 32))
    )
    assert exported.exists()

    feat_path = tmp_path / "feat.geojson"
    feat_path.write_text(
        json.dumps(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-46.65, -23.56], [-46.64, -23.55]],
                },
            }
        ),
        encoding="utf-8",
    )
    line = load_route_linestring(feat_path)
    assert isinstance(line, LineString)
    assert len(sample_route_points(line, 2, spacing_m=50.0)) == 2

    raw_line = tmp_path / "line.geojson"
    raw_line.write_text(
        json.dumps({"type": "LineString", "coordinates": [[-46.65, -23.56], [-46.64, -23.55]]}),
        encoding="utf-8",
    )
    assert load_route_linestring(raw_line).length > 0

    bad_geo = tmp_path / "bad.geojson"
    bad_geo.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="No LineString"):
        load_route_linestring(bad_geo)
