"""Geospatial utilities: UTM projection, EXIF GPS, synthetic routes, dedup, and ISP."""

from .dedup import ClusterSummary, ObsPoint, aggregate_cluster, cluster_observations
from .exif import extract_exif_geo
from .isp import IspConfig, compute_isp, load_isp_config, split_linestring_segments
from .synthetic import load_route_linestring, sample_route_points
from .utm import from_utm_transformer, to_utm_transformer, utm_epsg_for_point

__all__ = [
    "ClusterSummary",
    "IspConfig",
    "ObsPoint",
    "aggregate_cluster",
    "cluster_observations",
    "compute_isp",
    "extract_exif_geo",
    "from_utm_transformer",
    "load_isp_config",
    "load_route_linestring",
    "sample_route_points",
    "split_linestring_segments",
    "to_utm_transformer",
    "utm_epsg_for_point",
]
