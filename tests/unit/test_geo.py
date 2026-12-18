"""Unit tests for geospatial modules: UTM, EXIF, synthetic routes, dedup, and ISP."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path

from shapely.geometry import LineString

from asfalto.geo.dedup import ObsPoint, aggregate_cluster, cluster_observations
from asfalto.geo.exif import extract_exif_geo
from asfalto.geo.isp import compute_isp, split_linestring_segments
from asfalto.geo.synthetic import load_route_linestring, sample_route_points
from asfalto.geo.utm import to_utm_transformer, utm_epsg_for_point


def test_utm_zone_for_sao_paulo() -> None:
    """Sao Paulo (-23.5505, -46.6333) maps to WGS84 / UTM zone 23S = EPSG:32723."""
    assert utm_epsg_for_point(-23.5505, -46.6333) == 32723
    # Northern hemisphere sanity check (Tokyo: 35.68, 139.69 -> UTM 54N = 32654)
    assert utm_epsg_for_point(35.68, 139.69) == 32654


def test_exif_gps_parsing(fixtures_dir: Path) -> None:
    """Fixture synthetic_pothole_01.jpg contains valid EXIF GPS and DateTimeOriginal."""
    pt, dt = extract_exif_geo(fixtures_dir / "images" / "synthetic_pothole_01.jpg")
    assert pt is not None
    assert -23.57 < pt.lat < -23.55
    assert -46.66 < pt.lon < -46.65
    assert pt.heading_deg is not None
    assert abs(pt.heading_deg - 125.5) < 0.1
    assert dt is not None
    assert dt.year == 2026

    # Image without EXIF returns (None, None)
    pt_none, dt_none = extract_exif_geo(fixtures_dir / "images" / "synthetic_clean_01.jpg")
    assert pt_none is None
    assert dt_none is None


def test_synthetic_route_spacing_5m(repo_root: Path) -> None:
    """Points sampled along demo route are spaced ~5 m apart in UTM with valid azimuths."""
    route = load_route_linestring(repo_root / "configs" / "demo" / "route_demo.geojson")
    pts = sample_route_points(route, n_points=10, spacing_m=5.0)
    assert len(pts) == 10
    _epsg, fwd = to_utm_transformer(pts[0].lat, pts[0].lon)
    for a, b in pairwise(pts):
        xa, ya = fwd.transform(a.lon, a.lat)
        xb, yb = fwd.transform(b.lon, b.lat)
        dist = math.hypot(xb - xa, yb - ya)
        assert abs(dist - 5.0) < 0.25
        assert a.heading_deg is not None and 0.0 <= a.heading_deg < 360.0


def test_cluster_merges_consecutive_frames() -> None:
    """Observations of same super-class within 5 m and 10 s collapse into a single cluster."""
    t0 = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
    obs = [
        ObsPoint(
            lat=-23.56140,
            lon=-46.65650,
            super_cls="pothole",
            cls="pothole",
            score=0.70,
            severity="medium",
            captured_at=t0,
            seq=0,
        ),
        ObsPoint(
            lat=-23.56142,  # ~2.2 m south
            lon=-46.65650,
            super_cls="pothole",
            cls="pothole",
            score=0.90,
            severity="high",
            captured_at=t0 + timedelta(seconds=2),
            seq=1,
        ),
        ObsPoint(
            lat=-23.56200,  # ~66 m away -> separate defect
            lon=-46.65650,
            super_cls="pothole",
            cls="pothole",
            score=0.80,
            severity="low",
            captured_at=t0 + timedelta(seconds=4),
            seq=2,
        ),
    ]
    clusters = cluster_observations(obs, eps_m=5.0, max_dt_s=10.0)
    assert clusters == [[0, 1], [2]]
    summary = aggregate_cluster(obs, clusters[0])
    assert summary.max_severity == "high"
    assert summary.max_score == 0.90
    assert summary.cls == "pothole"


def test_cluster_keeps_distinct_classes_apart() -> None:
    """Co-located observations with different super-classes never merge."""
    t0 = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
    obs = [
        ObsPoint(
            lat=-23.56140,
            lon=-46.65650,
            super_cls="pothole",
            cls="pothole",
            score=0.85,
            severity="high",
            captured_at=t0,
        ),
        ObsPoint(
            lat=-23.56140,
            lon=-46.65650,
            super_cls="crack",
            cls="crack_longitudinal",
            score=0.75,
            severity="low",
            captured_at=t0,
        ),
    ]
    clusters = cluster_observations(obs, eps_m=5.0, max_dt_s=10.0)
    assert clusters == [[0], [1]]


def test_isp_is_100_without_defects() -> None:
    """Zero defects yields ISP = 100.0 ('good')."""
    isp, label = compute_isp([], length_m=50.0)
    assert isp == 100.0
    assert label == "good"


def test_isp_monotonic_decreasing() -> None:
    """Adding more defects or higher severity strictly decreases ISP."""
    isp0, _ = compute_isp([], length_m=50.0)
    isp1, _ = compute_isp([("crack_longitudinal", "low")], length_m=50.0)
    isp2, _ = compute_isp([("crack_longitudinal", "low"), ("pothole", "medium")], length_m=50.0)
    isp3, label3 = compute_isp(
        [("pothole", "high"), ("pothole", "high"), ("crack_alligator", "high")],
        length_m=50.0,
    )
    assert isp0 > isp1 > isp2 > isp3
    assert label3 == "poor"


def test_isp_bounds() -> None:
    """ISP always stays within [0, 100] even under extreme defect density."""
    extreme = [("pothole", "high")] * 1000
    isp, label = compute_isp(extreme, length_m=10.0)
    assert 0.0 <= isp <= 100.0
    assert label == "poor"

    # Segment splitting sanity check
    line = LineString([(-46.6565, -23.5614), (-46.6550, -23.5625)])
    segs = split_linestring_segments(line, segment_length_m=50.0)
    assert len(segs) >= 3
    assert all(seg_len > 0 for _, seg_len in segs)
