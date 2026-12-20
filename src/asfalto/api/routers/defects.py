"""RFC 7946 GeoJSON defect query endpoints (`/v1/defects` and `/v1/defects/{id}`)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from asfalto.api.deps import parse_bbox_param
from asfalto.api.errors import ApiError
from asfalto.api.responses import build_geojson_collection, parse_uuid_or_404
from asfalto.config import Settings, get_settings
from asfalto.db.defects_repo import DefectFilter, get_defect_detail, query_defects_bbox
from asfalto.db.session import get_session

router = APIRouter(prefix="/v1", tags=["defects"])

GEOJSON_MEDIA_TYPE = "application/geo+json"


def _iso(val: datetime | None) -> str | None:
    return val.isoformat() if val is not None else None


def defect_row_to_feature(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a repository defect dict to an RFC 7946 Feature."""
    best_frame_id = row.get("best_frame_id")
    props: dict[str, Any] = {
        "kind": "defect",
        "cls": row["cls"],
        "super_cls": row["super_cls"],
        "status": row["status"],
        "max_severity": row["max_severity"],
        "max_score": round(float(row["max_score"]), 4),
        "n_observations": int(row["n_observations"]),
        "first_seen_at": _iso(row.get("first_seen_at")),
        "last_seen_at": _iso(row.get("last_seen_at")),
        "geo_source": row.get("geo_source"),
        "is_synthetic": bool(row["is_synthetic"]),
        "segment_id": str(row["segment_id"]) if row.get("segment_id") else None,
        "thumbnail_url": (
            f"/v1/frames/{best_frame_id}/image?overlay=true" if best_frame_id else None
        ),
    }
    return {
        "type": "Feature",
        "id": str(row["id"]),
        "geometry": row["geometry"],
        "properties": props,
    }


class _DefectAttrQuery:
    def __init__(
        self,
        cls: Annotated[str | None, Query()] = None,
        status: Annotated[str | None, Query()] = None,
        min_score: Annotated[float | None, Query(ge=0.0, le=1.0)] = None,
        since: Annotated[datetime | None, Query()] = None,
        include_synthetic: Annotated[bool, Query()] = False,
    ) -> None:
        self.cls = cls
        self.status = status
        self.min_score = min_score
        self.since = since
        self.include_synthetic = include_synthetic


class _DefectBBoxQuery:
    def __init__(
        self,
        bbox: Annotated[str, Query(description="minLon,minLat,maxLon,maxLat (WGS84)")],
        attrs: Annotated[_DefectAttrQuery, Depends()],
        limit: Annotated[int, Query(ge=1, le=5000)] = 5000,
    ) -> None:
        self.bbox = bbox
        self.attrs = attrs
        self.limit = limit


@router.get("/defects")
def list_defects(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    query: Annotated[_DefectBBoxQuery, Depends()],
) -> JSONResponse:
    """Return georeferenced road defects intersecting `bbox` as RFC 7946 FeatureCollection."""
    min_lon, min_lat, max_lon, max_lat = parse_bbox_param(query.bbox)
    rows = query_defects_bbox(
        session,
        DefectFilter(
            min_lon=min_lon,
            min_lat=min_lat,
            max_lon=max_lon,
            max_lat=max_lat,
            cls=query.attrs.cls,
            status=query.attrs.status,
            min_score=query.attrs.min_score,
            since=query.attrs.since,
            include_synthetic=query.attrs.include_synthetic,
            limit=query.limit,
        ),
    )
    fc = build_geojson_collection(
        request,
        settings,
        [defect_row_to_feature(r) for r in rows],
    )
    return JSONResponse(content=fc, media_type=GEOJSON_MEDIA_TYPE)


@router.get("/defects/{defect_id}")
def get_defect(
    defect_id: str,
    session: Annotated[Session, Depends(get_session)],
) -> JSONResponse:
    """Return a single defect Feature with its complete observation history."""
    uid = parse_uuid_or_404(defect_id, "defect_id")
    row = get_defect_detail(session, uid)
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"Defect not found: {defect_id}")

    feature = defect_row_to_feature(row)
    feature["properties"]["observations"] = [
        {
            "observation_id": str(o["id"]),
            "frame_id": str(o["frame_id"]),
            "inspection_id": str(o["inspection_id"]),
            "cls": o["cls"],
            "super_cls": o["super_cls"],
            "score": round(float(o["score"]), 4),
            "bbox": {"x1": o["x1"], "y1": o["y1"], "x2": o["x2"], "y2": o["y2"]},
            "severity": o["severity"],
            "review_status": o["review_status"],
            "captured_at": _iso(o.get("captured_at")),
            "geo_source": o.get("geo_source"),
            "attribution": o.get("attribution"),
            "image_url": f"/v1/frames/{o['frame_id']}/image?overlay=true",
        }
        for o in row["observations"]
    ]
    return JSONResponse(content=feature, media_type=GEOJSON_MEDIA_TYPE)
