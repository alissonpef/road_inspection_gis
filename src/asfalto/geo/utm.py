"""Local UTM zone lookup and pyproj transformers for metric spatial calculations."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry


def utm_epsg_for_point(lat: float, lon: float) -> int:
    """Return WGS84 UTM EPSG code (326xx north / 327xx south) for `(lat, lon)`."""
    zone = max(1, min(60, int((lon + 180.0) // 6.0) + 1))
    return (32600 if lat >= 0.0 else 32700) + zone


@lru_cache(maxsize=64)
def _transformer(src_epsg: int, dst_epsg: int) -> Transformer:
    return Transformer.from_crs(f"EPSG:{src_epsg}", f"EPSG:{dst_epsg}", always_xy=True)


def to_utm_transformer(lat: float, lon: float) -> tuple[int, Transformer]:
    """Return `(utm_epsg, Transformer(EPSG:4326 -> UTM))` with `(lon, lat)` axis order."""
    epsg = utm_epsg_for_point(lat, lon)
    return epsg, _transformer(4326, epsg)


def from_utm_transformer(epsg: int) -> Transformer:
    """Return `Transformer(UTM -> EPSG:4326)` with `(x, y) -> (lon, lat)` order."""
    return _transformer(epsg, 4326)


def transform_geometry[GeomT: BaseGeometry](geom: GeomT, transformer: Transformer) -> GeomT:
    """Apply a pyproj `Transformer` to a Shapely geometry without deprecated `ops.transform`."""
    transformed: GeomT = shapely.transform(
        geom,
        lambda coords: np.column_stack(transformer.transform(coords[:, 0], coords[:, 1])),
    )
    return transformed
