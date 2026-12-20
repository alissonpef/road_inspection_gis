"""Unit tests for GPX parsing/sampling, homography projection, and EgoBlur privacy."""

from __future__ import annotations

import math
from datetime import timedelta
from pathlib import Path

import cv2

from asfalto.geo.gpx import interpolate_gpx_at_time, parse_gpx, sample_gpx_offsets_by_distance
from asfalto.geo.projection import estimate_forward_distance_m, project_defect_location
from asfalto.geo.utm import to_utm_transformer
from asfalto.privacy.anonymizer import blur_faces_and_plates
from asfalto.schemas.primitives import BBox


def test_gpx_parse_interpolate_and_sample(fixtures_dir: Path) -> None:
    """Fixture track_small.gpx parses 30 points and samples ~5 m intervals."""
    track = parse_gpx((fixtures_dir / "gpx" / "track_small.gpx").read_bytes())
    assert len(track.points) == 30
    assert track.start_time is not None and track.end_time is not None
    assert 70.0 < track.total_length_m < 120.0

    mid_time = track.start_time + timedelta(seconds=5.0)
    pt = interpolate_gpx_at_time(track, mid_time)
    assert track.points[-1].lat <= pt.lat <= track.points[0].lat
    assert pt.heading_deg is not None and 0.0 <= pt.heading_deg < 360.0

    samples = sample_gpx_offsets_by_distance(track, sample_every_m=5.0)
    assert len(samples) >= 15


def test_projection_forward_and_clamped_30m() -> None:
    """Homography projects bbox forward along heading and clamps distance <= 30 m (R-07)."""
    near_box = BBox(x1=0.45, y1=0.75, x2=0.55, y2=0.92)
    far_box = BBox(x1=0.45, y1=0.48, x2=0.55, y2=0.51)

    d_near, _ = estimate_forward_distance_m(near_box)
    d_far, _ = estimate_forward_distance_m(far_box)
    assert 0.0 < d_near < d_far <= 30.0

    lat0, lon0 = -23.5614, -46.6565
    lat1, lon1 = project_defect_location(
        camera_lat=lat0, camera_lon=lon0, heading_deg=0.0, bbox=near_box
    )
    # Heading 0 (North) must shift latitude northward within 30 m
    assert lat1 > lat0
    _epsg, fwd = to_utm_transformer(lat0, lon0)
    x0, y0 = fwd.transform(lon0, lat0)
    x1, y1 = fwd.transform(lon1, lat1)
    assert 0.5 < math.hypot(x1 - x0, y1 - y0) <= 30.5


def test_egoblur_returns_blurred_flag(fixtures_dir: Path) -> None:
    """EgoBlur anonymizer returns same-shape image and sets privacy_blurred=True."""
    img = cv2.imread(str(fixtures_dir / "images" / "synthetic_pothole_01.jpg"))
    assert img is not None
    out, blurred = blur_faces_and_plates(img)
    assert out.shape == img.shape
    assert blurred is True
