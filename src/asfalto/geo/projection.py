"""Flat-ground homography forward projection for defect geolocation."""

from __future__ import annotations

import math
from dataclasses import dataclass

from asfalto.geo.utm import from_utm_transformer, to_utm_transformer
from asfalto.schemas.primitives import BBox

_MIN_RAY_DOWN_RAD = 0.02
_MAX_LATERAL_M = 6.0


@dataclass(frozen=True)
class CameraGeometry:
    """Monocular dashcam/smartphone mounting parameters for ground projection."""

    camera_height_m: float = 1.3
    pitch_deg: float = 10.0
    hfov_deg: float = 70.0
    aspect_ratio: float = 16.0 / 9.0
    max_dist_m: float = 30.0


def estimate_forward_distance_m(
    bbox: BBox,
    camera: CameraGeometry | None = None,
) -> tuple[float, float]:
    """Estimate `(forward_m, lateral_m)` ground offset of bbox bottom-center on a flat road."""
    cfg = camera or CameraGeometry()
    vfov_rad = 2.0 * math.atan(
        math.tan(math.radians(cfg.hfov_deg) / 2.0) / max(cfg.aspect_ratio, 1e-6)
    )
    dx_norm = (bbox.x1 + bbox.x2) / 2.0 - 0.5
    dy_norm = bbox.y2 - 0.5

    ray_down_rad = math.radians(cfg.pitch_deg) + dy_norm * vfov_rad
    if ray_down_rad <= _MIN_RAY_DOWN_RAD:
        forward_m = cfg.max_dist_m
    else:
        forward_m = min(cfg.max_dist_m, max(0.0, cfg.camera_height_m / math.tan(ray_down_rad)))

    lateral_m = forward_m * math.tan(dx_norm * math.radians(cfg.hfov_deg))
    lateral_m = max(-_MAX_LATERAL_M, min(_MAX_LATERAL_M, lateral_m))
    return round(forward_m, 3), round(lateral_m, 3)


def project_defect_location(
    *,
    camera_lat: float,
    camera_lon: float,
    heading_deg: float | None,
    bbox: BBox,
    camera: CameraGeometry | None = None,
) -> tuple[float, float]:
    """Project camera `(lat, lon)` forward along `heading_deg` to defect ground position."""
    if heading_deg is None:
        return camera_lat, camera_lon

    fwd_m, lat_m = estimate_forward_distance_m(bbox, camera=camera)
    epsg, to_utm = to_utm_transformer(camera_lat, camera_lon)
    to_wgs = from_utm_transformer(epsg)
    cx, cy = to_utm.transform(camera_lon, camera_lat)

    rad = math.radians(heading_deg)
    ux, uy = math.sin(rad), math.cos(rad)
    rx, ry = math.cos(rad), -math.sin(rad)

    px = cx + fwd_m * ux + lat_m * rx
    py = cy + fwd_m * uy + lat_m * ry
    lon, lat = to_wgs.transform(px, py)
    return round(lat, 7), round(lon, 7)
