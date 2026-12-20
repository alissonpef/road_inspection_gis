"""GPX track parsing, time interpolation, and distance-based sampling."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

import gpxpy
from shapely.geometry import LineString

from asfalto.geo.utm import to_utm_transformer
from asfalto.schemas.primitives import GeoPoint

_MIN_GPX_POINTS = 2


@dataclass(frozen=True)
class GpxTrackPoint:
    """Single parsed GPX track point."""

    lat: float
    lon: float
    time: datetime


@dataclass(frozen=True)
class ParsedGpxTrack:
    """Parsed GPX track with points, LineString, and cumulative metric distances."""

    points: list[GpxTrackPoint]
    linestring: LineString
    cumulative_m: list[float]

    @property
    def start_time(self) -> datetime | None:
        """Timestamp of the first track point."""
        return self.points[0].time if self.points else None

    @property
    def end_time(self) -> datetime | None:
        """Timestamp of the last track point."""
        return self.points[-1].time if self.points else None

    @property
    def total_length_m(self) -> float:
        """Total track length in meters."""
        return self.cumulative_m[-1] if self.cumulative_m else 0.0


def _azimuth_deg(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.degrees(math.atan2(x2 - x1, y2 - y1)) % 360.0


def _normalize_point_time(raw_time: datetime | None, fallback_idx: int) -> datetime:
    if raw_time is None:
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=fallback_idx)
    if raw_time.tzinfo is None:
        return raw_time.replace(tzinfo=UTC)
    return raw_time


def _collect_track_points(gpx: Any) -> list[GpxTrackPoint]:
    segments = (seg for track in gpx.tracks for seg in track.segments)
    raw_points = (pt for seg in segments for pt in seg.points)
    pts: list[GpxTrackPoint] = []
    for pt in raw_points:
        if pt.latitude is None or pt.longitude is None:
            continue
        t = _normalize_point_time(pt.time, len(pts))
        pts.append(GpxTrackPoint(lat=float(pt.latitude), lon=float(pt.longitude), time=t))
    return pts


def parse_gpx(raw_xml: bytes | str) -> ParsedGpxTrack:
    """Parse GPX XML bytes/str into timestamped points, LineString, and cumulative distances."""
    text_xml = raw_xml.decode("utf-8") if isinstance(raw_xml, bytes) else raw_xml
    pts = _collect_track_points(gpxpy.parse(text_xml))
    if len(pts) < _MIN_GPX_POINTS:
        raise ValueError("GPX track must contain at least 2 trackpoints.")

    pts.sort(key=lambda p: p.time)
    _epsg, fwd = to_utm_transformer(pts[0].lat, pts[0].lon)
    utm_xy = [fwd.transform(p.lon, p.lat) for p in pts]
    cum: list[float] = [0.0]
    for (x1, y1), (x2, y2) in pairwise(utm_xy):
        cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))

    line = LineString([(p.lon, p.lat) for p in pts])
    return ParsedGpxTrack(points=pts, linestring=line, cumulative_m=cum)


def interpolate_gpx_at_time(
    track: ParsedGpxTrack,
    target_time: datetime,
    *,
    clock_offset_s: float = 0.0,
) -> GeoPoint:
    """Linearly interpolate `(lat, lon, heading_deg)` at `target_time + clock_offset_s`."""
    t_query = target_time + timedelta(seconds=clock_offset_s)
    if t_query.tzinfo is None:
        t_query = t_query.replace(tzinfo=UTC)

    pts = track.points
    _epsg, fwd = to_utm_transformer(pts[0].lat, pts[0].lon)

    if t_query <= pts[0].time:
        x1, y1 = fwd.transform(pts[0].lon, pts[0].lat)
        x2, y2 = fwd.transform(pts[1].lon, pts[1].lat)
        return GeoPoint(lat=pts[0].lat, lon=pts[0].lon, heading_deg=_azimuth_deg(x1, y1, x2, y2))
    if t_query >= pts[-1].time:
        x1, y1 = fwd.transform(pts[-2].lon, pts[-2].lat)
        x2, y2 = fwd.transform(pts[-1].lon, pts[-1].lat)
        return GeoPoint(lat=pts[-1].lat, lon=pts[-1].lon, heading_deg=_azimuth_deg(x1, y1, x2, y2))

    for a, b in pairwise(pts):
        if a.time <= t_query <= b.time:
            span = (b.time - a.time).total_seconds()
            frac = ((t_query - a.time).total_seconds() / span) if span > 0 else 0.0
            lat = a.lat + (b.lat - a.lat) * frac
            lon = a.lon + (b.lon - a.lon) * frac
            xa, ya = fwd.transform(a.lon, a.lat)
            xb, yb = fwd.transform(b.lon, b.lat)
            return GeoPoint(lat=lat, lon=lon, heading_deg=_azimuth_deg(xa, ya, xb, yb))

    return GeoPoint(lat=pts[-1].lat, lon=pts[-1].lon)


def sample_gpx_offsets_by_distance(
    track: ParsedGpxTrack,
    *,
    sample_every_m: float = 5.0,
) -> list[tuple[float, datetime, GeoPoint]]:
    """Return `(elapsed_s, timestamp, GeoPoint)` sampled every `sample_every_m` meters."""
    if sample_every_m <= 0:
        raise ValueError("sample_every_m must be > 0")
    start = track.points[0].time
    total = track.total_length_m
    if total <= 0:
        return [(0.0, start, interpolate_gpx_at_time(track, start))]

    samples: list[tuple[float, datetime, GeoPoint]] = []
    target_d = 0.0
    cum, pts = track.cumulative_m, track.points
    _epsg, fwd = to_utm_transformer(pts[0].lat, pts[0].lon)

    idx = 0
    while target_d <= total:
        while idx < len(cum) - 2 and cum[idx + 1] < target_d:
            idx += 1
        d0, d1 = cum[idx], cum[idx + 1]
        frac = (target_d - d0) / (d1 - d0) if d1 > d0 else 0.0
        a, b = pts[idx], pts[idx + 1]
        dt_s = (b.time - a.time).total_seconds() * frac
        ts = a.time + timedelta(seconds=dt_s)
        xa, ya = fwd.transform(a.lon, a.lat)
        xb, yb = fwd.transform(b.lon, b.lat)
        pt = GeoPoint(
            lat=a.lat + (b.lat - a.lat) * frac,
            lon=a.lon + (b.lon - a.lon) * frac,
            heading_deg=_azimuth_deg(xa, ya, xb, yb),
        )
        samples.append(((ts - start).total_seconds(), ts, pt))
        target_d += sample_every_m

    return samples
