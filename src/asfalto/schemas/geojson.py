"""RFC 7946 GeoJSON response schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .primitives import Strict


class PointGeometry(Strict):
    """RFC 7946 Point geometry (WGS84 lon, lat)."""

    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float]


class LineStringGeometry(Strict):
    """RFC 7946 LineString geometry (WGS84 lon, lat pairs)."""

    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]] = Field(min_length=2)


class GeoJSONMetadata(Strict):
    """Foreign-member metadata block attached to FeatureCollections."""

    generated_at: str
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    model_versions: dict[str, str] = Field(default_factory=dict)
    isp_definition: str = "Proprietary asfalto ISP v1 (not ASTM D6433 PCI)"
    attribution: list[str] = Field(default_factory=list)


class Feature(Strict):
    """RFC 7946 Feature."""

    type: Literal["Feature"] = "Feature"
    id: str
    geometry: PointGeometry | LineStringGeometry
    properties: dict[str, Any]


class FeatureCollection(Strict):
    """RFC 7946 FeatureCollection with asfalto metadata extension."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    metadata: GeoJSONMetadata | None = None
    features: list[Feature] = Field(default_factory=list)
