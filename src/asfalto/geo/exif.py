"""EXIF GPS and capture timestamp extraction via Pillow and piexif."""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import piexif
from PIL import Image, UnidentifiedImageError

from asfalto.schemas.primitives import GeoPoint

logger = logging.getLogger(__name__)
_RATIONAL_PAIR_LEN = 2


def _rational_to_float(val: object) -> float:
    if isinstance(val, tuple) and len(val) == _RATIONAL_PAIR_LEN:
        num, den = val
        return float(num) / float(den) if den else 0.0
    if isinstance(val, (int, float)):
        return float(val)
    return 0.0


def _dms_to_deg(dms: tuple[object, object, object], ref: bytes | str) -> float:
    deg = (
        _rational_to_float(dms[0])
        + _rational_to_float(dms[1]) / 60.0
        + _rational_to_float(dms[2]) / 3600.0
    )
    ref_str = ref.decode("ascii", errors="ignore") if isinstance(ref, bytes) else str(ref)
    return -deg if ref_str.upper() in {"S", "W"} else deg


def _load_exif_dict(source: Path | bytes) -> dict[str, Any] | None:
    try:
        raw_bytes = source.read_bytes() if isinstance(source, Path) else source
        with Image.open(io.BytesIO(raw_bytes)) as img:
            exif_bytes = img.info.get("exif")
        if not exif_bytes:
            return None
        loaded: dict[str, Any] = piexif.load(exif_bytes)
    except (OSError, UnidentifiedImageError, ValueError, KeyError, TypeError) as exc:
        logger.debug("Failed to parse EXIF metadata: %s", exc)
        return None
    return loaded


def _parse_capture_datetime(exif_ifd: dict[int, Any]) -> datetime | None:
    raw_dt = exif_ifd.get(piexif.ExifIFD.DateTimeOriginal)
    if not raw_dt:
        return None
    dt_str = raw_dt.decode("ascii", errors="ignore") if isinstance(raw_dt, bytes) else str(raw_dt)
    try:
        return datetime.strptime(dt_str.strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def extract_exif_geo(source: Path | bytes) -> tuple[GeoPoint | None, datetime | None]:
    """Extract `(GeoPoint, captured_at)` from JPEG EXIF metadata if present."""
    exif_dict = _load_exif_dict(source)
    if exif_dict is None:
        return None, None

    captured_at = _parse_capture_datetime(exif_dict.get("Exif", {}))
    gps_ifd = exif_dict.get("GPS", {})
    lat_dms = gps_ifd.get(piexif.GPSIFD.GPSLatitude)
    lat_ref = gps_ifd.get(piexif.GPSIFD.GPSLatitudeRef)
    lon_dms = gps_ifd.get(piexif.GPSIFD.GPSLongitude)
    lon_ref = gps_ifd.get(piexif.GPSIFD.GPSLongitudeRef)
    if not (lat_dms and lat_ref and lon_dms and lon_ref):
        return None, captured_at

    lat = _dms_to_deg(lat_dms, lat_ref)
    lon = _dms_to_deg(lon_dms, lon_ref)
    raw_dir = gps_ifd.get(piexif.GPSIFD.GPSImgDirection)
    heading = (_rational_to_float(raw_dir) % 360.0) if raw_dir is not None else None
    return GeoPoint(lat=lat, lon=lon, heading_deg=heading), captured_at
