"""Spatial and HITL read queries for defects, road segments, and review queues."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_MAX_BBOX_LIMIT = 5000


@dataclass(frozen=True)
class DefectFilter:
    """Spatial and attribute filters for querying road defects within a bounding box."""

    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float
    cls: str | None = None
    status: str | None = None
    min_score: float | None = None
    since: datetime | None = None
    include_synthetic: bool = False
    limit: int = _MAX_BBOX_LIMIT


def query_defects_bbox(session: Session, filt: DefectFilter) -> list[dict[str, Any]]:
    """Query defects within bbox using GIST index (`ix_defects_geom`) and lateral join."""
    sql = text(
        """
        SELECT d.id, d.cls, d.super_cls, d.status, d.max_severity, d.max_score,
               d.n_observations, d.first_seen_at, d.last_seen_at, d.is_synthetic,
               d.segment_id,
               ST_AsGeoJSON(d.geom)::json AS geometry,
               best.geo_source,
               best.best_frame_id
        FROM defects d
        LEFT JOIN LATERAL (
            SELECT f.geo_source, f.id AS best_frame_id
            FROM observations o
            JOIN frames f ON f.id = o.frame_id
            WHERE o.defect_id = d.id
            ORDER BY o.score DESC
            LIMIT 1
        ) best ON TRUE
        WHERE d.geom && ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
          AND (:include_synthetic OR NOT d.is_synthetic)
          AND d.status <> 'rejected'
          AND (CAST(:cls AS text) IS NULL OR d.cls = :cls OR d.super_cls = :cls)
          AND (CAST(:status AS text) IS NULL OR d.status = :status)
          AND (CAST(:min_score AS float) IS NULL OR d.max_score >= :min_score)
          AND (CAST(:since AS timestamptz) IS NULL OR d.last_seen_at >= :since)
        LIMIT :limit
        """
    )
    params = {
        "min_lon": filt.min_lon,
        "min_lat": filt.min_lat,
        "max_lon": filt.max_lon,
        "max_lat": filt.max_lat,
        "include_synthetic": filt.include_synthetic,
        "cls": filt.cls,
        "status": filt.status,
        "min_score": filt.min_score,
        "since": filt.since,
        "limit": min(_MAX_BBOX_LIMIT, max(1, filt.limit)),
    }
    return [dict(r) for r in session.execute(sql, params).mappings().all()]


def get_defect_detail(session: Session, defect_id: uuid.UUID) -> dict[str, Any] | None:
    """Return a single defect with its full chronological observation history."""
    row = (
        session.execute(
            text(
                """
                SELECT d.id, d.cls, d.super_cls, d.status, d.max_severity, d.max_score,
                       d.n_observations, d.first_seen_at, d.last_seen_at, d.is_synthetic,
                       d.segment_id, ST_AsGeoJSON(d.geom)::json AS geometry
                FROM defects d
                WHERE d.id = :did
                """
            ),
            {"did": defect_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None

    obs = (
        session.execute(
            text(
                """
                SELECT o.id, o.frame_id, f.inspection_id, o.cls, o.super_cls, o.score,
                       o.x1, o.y1, o.x2, o.y2, o.severity, o.review_status,
                       f.captured_at, f.geo_source, f.attribution, o.created_at
                FROM observations o
                JOIN frames f ON f.id = o.frame_id
                WHERE o.defect_id = :did
                ORDER BY COALESCE(f.captured_at, o.created_at) ASC
                """
            ),
            {"did": defect_id},
        )
        .mappings()
        .all()
    )
    detail = dict(row)
    detail["observations"] = [dict(o) for o in obs]
    return detail


def query_segments_bbox(
    session: Session,
    bbox: tuple[float, float, float, float],
    *,
    inspection_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Query road segments intersecting `(min_lon, min_lat, max_lon, max_lat)`."""
    min_lon, min_lat, max_lon, max_lat = bbox
    rows = (
        session.execute(
            text(
                """
                SELECT id, inspection_id, source, seq, length_m, isp, isp_class,
                       n_defects, computed_at, ST_AsGeoJSON(geom)::json AS geometry
                FROM road_segments
                WHERE geom && ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
                  AND (CAST(:insp_id AS uuid) IS NULL OR inspection_id = :insp_id)
                ORDER BY seq ASC NULLS LAST
                """
            ),
            {
                "min_lon": min_lon,
                "min_lat": min_lat,
                "max_lon": max_lon,
                "max_lat": max_lat,
                "insp_id": inspection_id,
            },
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def export_inspection_features(
    session: Session,
    inspection_id: uuid.UUID,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Return `(defects, segments, attributions)` associated with an inspection."""
    defects = (
        session.execute(
            text(
                """
                SELECT DISTINCT ON (d.id)
                       d.id, d.cls, d.super_cls, d.status, d.max_severity, d.max_score,
                       d.n_observations, d.first_seen_at, d.last_seen_at, d.is_synthetic,
                       d.segment_id, ST_AsGeoJSON(d.geom)::json AS geometry,
                       f.geo_source, f.id AS best_frame_id
                FROM defects d
                JOIN observations o ON o.defect_id = d.id
                JOIN frames f ON f.id = o.frame_id
                WHERE f.inspection_id = :insp_id
                  AND d.status <> 'rejected'
                ORDER BY d.id, o.score DESC
                """
            ),
            {"insp_id": inspection_id},
        )
        .mappings()
        .all()
    )
    segments = (
        session.execute(
            text(
                """
                SELECT id, inspection_id, source, seq, length_m, isp, isp_class,
                       n_defects, computed_at, ST_AsGeoJSON(geom)::json AS geometry
                FROM road_segments
                WHERE inspection_id = :insp_id
                ORDER BY seq ASC NULLS LAST
                """
            ),
            {"insp_id": inspection_id},
        )
        .mappings()
        .all()
    )
    attrs = (
        session.execute(
            text(
                """
                SELECT DISTINCT attribution
                FROM frames
                WHERE inspection_id = :insp_id AND attribution IS NOT NULL
                """
            ),
            {"insp_id": inspection_id},
        )
        .scalars()
        .all()
    )
    return [dict(r) for r in defects], [dict(r) for r in segments], [str(a) for a in attrs]


def list_pending_review_rows(
    session: Session,
    *,
    limit: int,
    uncertain_bounds: tuple[float, float],
    cls: str | None = None,
    score_range: tuple[float | None, float | None] = (None, None),
) -> list[dict[str, Any]]:
    """Query pending observations prioritized by uncertain score interval then newest."""
    uncertain_min, uncertain_max = uncertain_bounds
    min_score, max_score = score_range
    rows = (
        session.execute(
            text(
                """
                SELECT o.id, o.defect_id, o.frame_id, o.cls, o.score,
                       o.x1, o.y1, o.x2, o.y2, f.captured_at,
                       ST_Y(COALESCE(o.geom, f.geom)) AS lat,
                       ST_X(COALESCE(o.geom, f.geom)) AS lon
                FROM observations o
                JOIN frames f ON f.id = o.frame_id
                WHERE o.review_status = 'pending'
                  AND (CAST(:cls AS text) IS NULL OR o.cls = :cls OR o.super_cls = :cls)
                  AND (CAST(:min_score AS float) IS NULL OR o.score >= :min_score)
                  AND (CAST(:max_score AS float) IS NULL OR o.score <= :max_score)
                ORDER BY
                    CASE WHEN o.score >= :uncertain_min AND o.score <= :uncertain_max
                         THEN 0 ELSE 1 END ASC,
                    CASE WHEN o.score >= :uncertain_min AND o.score <= :uncertain_max
                         THEN o.score ELSE 1.0 END ASC,
                    o.created_at DESC
                LIMIT :limit
                """
            ),
            {
                "limit": limit,
                "cls": cls,
                "min_score": min_score,
                "max_score": max_score,
                "uncertain_min": uncertain_min,
                "uncertain_max": uncertain_max,
            },
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def count_active_defect_observations(session: Session, defect_id: uuid.UUID) -> int:
    """Count non-rejected observations linked to `defect_id`."""
    count = session.execute(
        text(
            "SELECT COUNT(*) FROM observations "
            "WHERE defect_id = :did AND review_status <> 'rejected'"
        ),
        {"did": defect_id},
    ).scalar_one()
    return int(count)


def list_reviewed_observations(
    session: Session,
    *,
    since: datetime | None = None,
) -> list[dict[str, Any]]:
    """Query accepted and relabeled observations for COCO training export."""
    rows = (
        session.execute(
            text(
                """
                SELECT o.id, o.frame_id, o.cls, o.x1, o.y1, o.x2, o.y2,
                       f.image_uri, f.width, f.height, f.privacy_mode
                FROM observations o
                JOIN frames f ON f.id = o.frame_id
                WHERE o.review_status IN ('accepted', 'relabeled')
                  AND (CAST(:since AS timestamptz) IS NULL OR o.created_at >= :since)
                ORDER BY o.created_at ASC
                """
            ),
            {"since": since},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]
