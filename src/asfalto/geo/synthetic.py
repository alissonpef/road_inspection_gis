"""Synthetic georeferencing along a GeoJSON LineString route."""

from __future__ import annotations

import json
import math
from pathlib import Path

from shapely.geometry import LineString, shape

from asfalto.geo.utm import from_utm_transformer, to_utm_transformer, transform_geometry
from asfalto.schemas.primitives import GeoPoint


def load_route_linestring(geojson_path: Path | str) -> LineString:
    """Load the first LineString geometry from a GeoJSON FeatureCollection or Feature."""
    data = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    if data.get("type") == "FeatureCollection":
        for feat in data.get("features", []):
            geom = shape(feat["geometry"])
            if isinstance(geom, LineString):
                return geom
    elif data.get("type") == "Feature":
        geom = shape(data["geometry"])
        if isinstance(geom, LineString):
            return geom
    elif data.get("type") == "LineString":
        return LineString(shape(data))
    raise ValueError(f"No LineString geometry found in {geojson_path}")


def _azimuth_deg(x1: float, y1: float, x2: float, y2: float) -> float:
    dx = x2 - x1
    dy = y2 - y1
    return math.degrees(math.atan2(dx, dy)) % 360.0


def sample_route_points(
    route: LineString | Path | str,
    n_points: int,
    *,
    spacing_m: float = 5.0,
) -> list[GeoPoint]:
    """Distribute `n_points` along `route` at `spacing_m` intervals with segment azimuth heading."""
    line = route if isinstance(route, LineString) else load_route_linestring(route)
    if n_points <= 0:
        return []
    lon0, lat0 = line.coords[0][:2]
    epsg, fwd = to_utm_transformer(lat0, lon0)
    inv = from_utm_transformer(epsg)
    line_utm = transform_geometry(line, fwd)
    total_len = float(line_utm.length)
    if total_len <= 0:
        raise ValueError("Route LineString has zero length")

    points: list[GeoPoint] = []
    step_lookahead = min(1.0, total_len / 10.0)
    for i in range(n_points):
        dist = (i * spacing_m) % total_len if i * spacing_m > total_len else i * spacing_m
        pt_utm = line_utm.interpolate(dist)
        if dist + step_lookahead <= total_len:
            next_utm = line_utm.interpolate(dist + step_lookahead)
            heading = _azimuth_deg(pt_utm.x, pt_utm.y, next_utm.x, next_utm.y)
        else:
            prev_utm = line_utm.interpolate(max(0.0, dist - step_lookahead))
            heading = _azimuth_deg(prev_utm.x, prev_utm.y, pt_utm.x, pt_utm.y)
        lon, lat = inv.transform(pt_utm.x, pt_utm.y)
        points.append(GeoPoint(lat=round(lat, 7), lon=round(lon, 7), heading_deg=round(heading, 2)))
    return points
