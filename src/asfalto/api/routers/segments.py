"""RFC 7946 GeoJSON road segment ISP endpoint (`/v1/segments`)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from asfalto.api.deps import parse_bbox_param
from asfalto.api.errors import ApiError
from asfalto.api.responses import build_geojson_collection
from asfalto.config import Settings, get_settings
from asfalto.db.defects_repo import query_segments_bbox
from asfalto.db.session import get_session

router = APIRouter(prefix="/v1", tags=["segments"])

GEOJSON_MEDIA_TYPE = "application/geo+json"


def segment_row_to_feature(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a repository road_segment row to an RFC 7946 LineString Feature."""
    return {
        "type": "Feature",
        "id": str(row["id"]),
        "geometry": row["geometry"],
        "properties": {
            "kind": "segment",
            "inspection_id": str(row["inspection_id"]) if row.get("inspection_id") else None,
            "source": row["source"],
            "seq": row.get("seq"),
            "length_m": round(float(row["length_m"]), 2),
            "isp": float(row["isp"]) if row.get("isp") is not None else None,
            "isp_class": row.get("isp_class"),
            "n_defects": int(row["n_defects"]),
        },
    }


@router.get("/segments")
def list_segments(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    bbox: Annotated[str, Query(description="minLon,minLat,maxLon,maxLat (WGS84)")],
    inspection_id: Annotated[str | None, Query()] = None,
) -> JSONResponse:
    """Return 50 m road segments with ISP scores intersecting `bbox` as GeoJSON."""
    bbox_tuple = parse_bbox_param(bbox)
    insp_uid: uuid.UUID | None = None
    if inspection_id is not None:
        try:
            insp_uid = uuid.UUID(inspection_id)
        except ValueError as exc:
            raise ApiError(422, "INVALID_INSPECTION_ID", "Invalid inspection_id UUID.") from exc

    rows = query_segments_bbox(session, bbox_tuple, inspection_id=insp_uid)
    fc = build_geojson_collection(
        request,
        settings,
        [segment_row_to_feature(r) for r in rows],
    )
    return JSONResponse(content=fc, media_type=GEOJSON_MEDIA_TYPE)
