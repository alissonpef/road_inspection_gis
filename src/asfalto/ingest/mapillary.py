"""Mapillary API v4 street-imagery ingestion CLI with CC BY-SA attribution."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from asfalto.config import get_settings

logger = logging.getLogger(__name__)
_MAX_BBOX_AREA_DEG2 = 0.01
_MAX_MAPILLARY_LIMIT = 5000
_BBOX_PARTS = 4
_CREATED_CODES = {200, 201}


@dataclass(frozen=True)
class MapillaryIngestConfig:
    """Parameters controlling Mapillary imagery ingestion into an inspection."""

    bbox: tuple[float, float, float, float]
    api_url: str
    token: str
    limit: int = 200
    inspection_name: str = "mapillary-br"
    api_key: str = ""
    mapillary_api_url: str | None = None


def validate_mapillary_bbox(bbox: tuple[float, float, float, float]) -> None:
    """Enforce Mapillary API v4 constraint: bbox area must be < 0.01 deg^2."""
    min_lon, min_lat, max_lon, max_lat = bbox
    area = (max_lon - min_lon) * (max_lat - min_lat)
    if area <= 0 or area >= _MAX_BBOX_AREA_DEG2:
        raise ValueError(
            f"Mapillary bbox area must be in (0, 0.01) deg^2, got {area:.6f} for {bbox}."
        )


def fetch_mapillary_metadata(
    bbox: tuple[float, float, float, float],
    *,
    token: str,
    limit: int = 200,
    client: httpx.Client | None = None,
    api_url: str | None = None,
) -> list[dict[str, Any]]:
    """Query Mapillary Graph API v4 for street images inside `bbox`."""
    validate_mapillary_bbox(bbox)
    if not token:
        raise ValueError("MAPILLARY_TOKEN is required to query Mapillary API v4.")

    endpoint = api_url or get_settings().mapillary_api_url
    params: dict[str, str | int] = {
        "access_token": token,
        "fields": "id,geometry,computed_geometry,captured_at,compass_angle,thumb_1024_url,creator",
        "bbox": ",".join(str(x) for x in bbox),
        "limit": min(_MAX_MAPILLARY_LIMIT, max(1, limit)),
    }
    own_client = client is None
    http = client or httpx.Client(timeout=30.0)
    try:
        resp = http.get(endpoint, params=params)
        resp.raise_for_status()
        payload = resp.json()
        return list(payload.get("data", []))
    finally:
        if own_client:
            http.close()


def _build_frame_form_data(item: dict[str, Any]) -> tuple[str, dict[str, str]] | None:
    thumb_url = item.get("thumb_1024_url")
    geom = item.get("computed_geometry") or item.get("geometry")
    if not thumb_url or not geom or not geom.get("coordinates"):
        return None
    lon, lat = geom["coordinates"][:2]
    heading = item.get("compass_angle")
    captured_ms = item.get("captured_at")
    captured_iso = (
        datetime.fromtimestamp(captured_ms / 1000.0, tz=UTC).isoformat() if captured_ms else None
    )
    creator = (item.get("creator") or {}).get("username") or "contributor"
    form_data: dict[str, str] = {
        "lat": str(lat),
        "lon": str(lon),
        "geo_source": "mapillary",
        "attribution": f"Images from Mapillary, CC BY-SA, by @{creator}",
        "external_id": str(item["id"]),
    }
    if heading is not None:
        form_data["heading_deg"] = str(float(heading) % 360.0)
    if captured_iso is not None:
        form_data["captured_at"] = captured_iso
    return str(thumb_url), form_data


def ingest_mapillary_bbox(cfg: MapillaryIngestConfig) -> dict[str, Any]:
    """Fetch up to `limit` Mapillary images in `bbox` and upload to an `asfalto` inspection."""
    items = fetch_mapillary_metadata(
        cfg.bbox,
        token=cfg.token,
        limit=cfg.limit,
        api_url=cfg.mapillary_api_url,
    )
    headers = {"X-API-Key": cfg.api_key} if cfg.api_key else {}

    with (
        httpx.Client(base_url=cfg.api_url, timeout=60.0) as api_client,
        httpx.Client(timeout=30.0, follow_redirects=True) as media_client,
    ):
        create_resp = api_client.post(
            "/v1/inspections",
            json={"name": cfg.inspection_name, "source": "mapillary"},
            headers=headers,
        )
        create_resp.raise_for_status()
        insp_id = create_resp.json()["id"]

        uploaded = 0
        for item in items:
            prepared = _build_frame_form_data(item)
            if prepared is None:
                continue
            thumb_url, form_data = prepared
            img_resp = media_client.get(thumb_url)
            img_resp.raise_for_status()
            up_resp = api_client.post(
                f"/v1/inspections/{insp_id}/frames",
                data=form_data,
                files={"image": (f"mapillary_{item['id']}.jpg", img_resp.content, "image/jpeg")},
                headers=headers,
            )
            if up_resp.status_code in _CREATED_CODES:
                uploaded += 1

        fin_resp = api_client.post(f"/v1/inspections/{insp_id}/finalize", headers=headers)
        fin_resp.raise_for_status()

    return {"inspection_id": insp_id, "fetched": len(items), "uploaded": uploaded}


def main() -> None:
    """CLI entrypoint for Mapillary bbox ingestion."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Ingest Mapillary imagery by WGS84 bbox.")
    parser.add_argument("--bbox", required=True, help="minLon,minLat,maxLon,maxLat (<0.01 deg^2)")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--api", default=settings.default_api_url)
    parser.add_argument("--name", default="mapillary-br")
    parser.add_argument("--token", default=None)
    args = parser.parse_args()

    parts = [float(x.strip()) for x in args.bbox.split(",")]
    if len(parts) != _BBOX_PARTS:
        raise SystemExit("--bbox must have 4 comma-separated floats")

    res = ingest_mapillary_bbox(
        MapillaryIngestConfig(
            bbox=(parts[0], parts[1], parts[2], parts[3]),
            api_url=args.api,
            token=args.token or settings.mapillary_token,
            limit=args.limit,
            inspection_name=args.name,
            api_key=settings.api_key,
            mapillary_api_url=settings.mapillary_api_url,
        )
    )
    sys.stdout.write(f"inspection_id={res['inspection_id']} uploaded={res['uploaded']} OK\n")


if __name__ == "__main__":
    main()
