"""Inspection finalization: dedup, historical merge, trajectory ISP, and repair checks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from geoalchemy2.elements import WKTElement
from shapely import wkt as shapely_wkt
from shapely.geometry import LineString
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from asfalto.db.models import DefectORM, InspectionORM, ObservationORM, RoadSegmentORM
from asfalto.geo.dedup import (
    RANK_SEVERITY,
    SEVERITY_RANK,
    ClusterSummary,
    ObsPoint,
    aggregate_cluster,
    cluster_observations,
)
from asfalto.geo.isp import IspConfig, compute_isp, load_isp_config, split_linestring_segments

_MIN_TRACK_POINTS = 2


@dataclass(frozen=True)
class FinalizeOptions:
    """Parameters controlling inspection deduplication, ISP slicing, and repair checks."""

    isp_config: IspConfig | None = None
    eps_m: float = 5.0
    max_dt_s: float = 10.0
    merge_radius_m: float = 5.0
    repaired_radius_m: float = 10.0
    osm_snap_radius_m: float = 15.0


def _point_wkt(lon: float, lat: float) -> WKTElement:
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def _line_wkt(line: LineString) -> WKTElement:
    return WKTElement(line.wkt, srid=4326)


def find_defect_within_radius(
    session: Session,
    *,
    super_cls: str,
    lon: float,
    lat: float,
    radius_m: float = 5.0,
) -> uuid.UUID | None:
    """Execute spatial nearest-defect query using `ix_defects_geog` (`ST_DWithin` in meters)."""
    q2 = text(
        """
        SELECT id FROM defects
        WHERE super_cls = :super_cls
          AND status <> 'rejected'
          AND ST_DWithin(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :radius_m
              )
        ORDER BY geom::geography <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
        LIMIT 1
        """
    )
    row = session.execute(
        q2,
        {"super_cls": super_cls, "lon": lon, "lat": lat, "radius_m": radius_m},
    ).first()
    return row[0] if row is not None else None


def _load_frame_coords(session: Session, inspection_id: uuid.UUID) -> list[tuple[float, float]]:
    rows = (
        session.execute(
            text(
                """
                SELECT ST_X(geom) AS lon, ST_Y(geom) AS lat
                FROM frames
                WHERE inspection_id = :insp_id
                  AND geom IS NOT NULL
                ORDER BY seq ASC
                """
            ),
            {"insp_id": inspection_id},
        )
        .mappings()
        .all()
    )
    dedup_coords: list[tuple[float, float]] = []
    for row in rows:
        coord = (float(row["lon"]), float(row["lat"]))
        if not dedup_coords or dedup_coords[-1] != coord:
            dedup_coords.append(coord)
    return dedup_coords


def _load_observation_rows(
    session: Session,
    inspection_id: uuid.UUID,
) -> list[dict[str, Any]]:
    rows = (
        session.execute(
            text(
                """
                SELECT o.id, o.frame_id, o.cls, o.super_cls, o.score, o.severity,
                       COALESCE(ST_X(o.geom), ST_X(f.geom)) AS lon,
                       COALESCE(ST_Y(o.geom), ST_Y(f.geom)) AS lat,
                       f.captured_at, f.seq, f.geo_source
                FROM observations o
                JOIN frames f ON f.id = o.frame_id
                WHERE f.inspection_id = :insp_id
                  AND o.review_status <> 'rejected'
                  AND COALESCE(o.geom, f.geom) IS NOT NULL
                ORDER BY f.seq ASC
                """
            ),
            {"insp_id": inspection_id},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def _to_obs_points(obs_rows: list[dict[str, Any]]) -> list[ObsPoint]:
    return [
        ObsPoint(
            lat=float(r["lat"]),
            lon=float(r["lon"]),
            super_cls=str(r["super_cls"]),
            cls=str(r["cls"]),
            score=float(r["score"]),
            severity=str(r["severity"]),
            captured_at=r["captured_at"],
            seq=int(r["seq"]),
            obs_id=str(r["id"]),
        )
        for r in obs_rows
    ]


def _merge_cluster_into_defect(
    session: Session,
    defect: DefectORM,
    obs_by_id: dict[uuid.UUID, ObservationORM],
    cluster_obs_ids: list[uuid.UUID],
    summary: ClusterSummary,
) -> None:
    new_links = 0
    for oid in cluster_obs_ids:
        obs_obj = obs_by_id.get(oid)
        if obs_obj is not None and obs_obj.defect_id != defect.id:
            obs_obj.defect_id = defect.id
            new_links += 1

    if new_links == 0:
        return

    old_coords = (
        session.execute(
            text("SELECT ST_X(geom) AS lon, ST_Y(geom) AS lat FROM defects WHERE id = :id"),
            {"id": defect.id},
        )
        .mappings()
        .one()
    )
    old_n = max(1, defect.n_observations)
    total_n = old_n + new_links
    new_lon = (float(old_coords["lon"]) * old_n + summary.lon * new_links) / total_n
    new_lat = (float(old_coords["lat"]) * old_n + summary.lat * new_links) / total_n
    defect.geom = _point_wkt(new_lon, new_lat)
    defect.n_observations = total_n
    defect.max_score = max(defect.max_score, summary.max_score)
    old_rank = SEVERITY_RANK.get(defect.max_severity, 0)
    new_rank = SEVERITY_RANK.get(summary.max_severity, 0)
    defect.max_severity = RANK_SEVERITY[max(old_rank, new_rank)]
    if summary.first_seen_at is not None and (
        defect.first_seen_at is None or summary.first_seen_at < defect.first_seen_at
    ):
        defect.first_seen_at = summary.first_seen_at
    if summary.last_seen_at is not None and (
        defect.last_seen_at is None or summary.last_seen_at > defect.last_seen_at
    ):
        defect.last_seen_at = summary.last_seen_at
    if defect.status == "repaired_suspected":
        defect.status = "open"


def _create_defect_from_cluster(
    session: Session,
    obs_by_id: dict[uuid.UUID, ObservationORM],
    cluster_obs_ids: list[uuid.UUID],
    summary: ClusterSummary,
    *,
    is_synthetic: bool,
) -> DefectORM:
    now_ts = datetime.now(UTC)
    defect = DefectORM(
        cls=summary.cls,
        super_cls=summary.super_cls,
        geom=_point_wkt(summary.lon, summary.lat),
        status="open",
        max_severity=summary.max_severity,
        max_score=summary.max_score,
        n_observations=len(cluster_obs_ids),
        first_seen_at=summary.first_seen_at or now_ts,
        last_seen_at=summary.last_seen_at or now_ts,
        is_synthetic=is_synthetic,
    )
    session.add(defect)
    session.flush()
    for oid in cluster_obs_ids:
        obs_obj = obs_by_id.get(oid)
        if obs_obj is not None:
            obs_obj.defect_id = defect.id
    return defect


def _persist_clusters(
    session: Session,
    obs_rows: list[dict[str, Any]],
    opts: FinalizeOptions,
) -> set[uuid.UUID]:
    obs_points = _to_obs_points(obs_rows)
    clusters = cluster_observations(obs_points, eps_m=opts.eps_m, max_dt_s=opts.max_dt_s)
    if not clusters:
        return set()

    all_obs_ids = [uuid.UUID(str(r["id"])) for r in obs_rows]
    obs_orm_rows = session.execute(
        select(ObservationORM).where(ObservationORM.id.in_(all_obs_ids))
    ).scalars()
    obs_by_id = {row.id: row for row in obs_orm_rows}

    observed_defect_ids: set[uuid.UUID] = set()
    for idxs in clusters:
        summary = aggregate_cluster(obs_points, idxs)
        cluster_obs_ids = [uuid.UUID(str(obs_rows[i]["id"])) for i in idxs]
        is_synth = any(str(obs_rows[i]["geo_source"]) == "synthetic" for i in idxs)

        existing_id = find_defect_within_radius(
            session,
            super_cls=summary.super_cls,
            lon=summary.lon,
            lat=summary.lat,
            radius_m=opts.merge_radius_m,
        )
        defect = session.get(DefectORM, existing_id) if existing_id is not None else None
        if defect is not None:
            _merge_cluster_into_defect(session, defect, obs_by_id, cluster_obs_ids, summary)
        else:
            defect = _create_defect_from_cluster(
                session,
                obs_by_id,
                cluster_obs_ids,
                summary,
                is_synthetic=is_synth,
            )
        observed_defect_ids.add(defect.id)
    return observed_defect_ids


def _resolve_track_linestring(
    session: Session,
    insp: InspectionORM,
    dedup_coords: list[tuple[float, float]],
) -> LineString | None:
    if insp.track is not None:
        wkt_track = session.execute(
            text("SELECT ST_AsText(track) FROM inspections WHERE id = :id"),
            {"id": insp.id},
        ).scalar_one_or_none()
        if wkt_track:
            geom_loaded = shapely_wkt.loads(wkt_track)
            if isinstance(geom_loaded, LineString):
                return geom_loaded
        return None
    if len(dedup_coords) >= _MIN_TRACK_POINTS:
        track_line = LineString(dedup_coords)
        insp.track = _line_wkt(track_line)
        return track_line
    return None


def _rebuild_trajectory_segments(
    session: Session,
    inspection_id: uuid.UUID,
    track_line: LineString,
    cfg: IspConfig,
) -> None:
    session.execute(
        text("DELETE FROM road_segments WHERE inspection_id = :id AND source = 'trajectory'"),
        {"id": inspection_id},
    )
    segments = split_linestring_segments(track_line, segment_length_m=cfg.segment_length_m)
    if not segments:
        return

    now_ts = datetime.now(UTC)
    seg_rows = [
        RoadSegmentORM(
            inspection_id=inspection_id,
            source="trajectory",
            seq=seq_idx,
            geom=_line_wkt(seg_line),
            length_m=seg_len_m,
            computed_at=now_ts,
        )
        for seq_idx, (seg_line, seg_len_m) in enumerate(segments)
    ]
    session.add_all(seg_rows)
    session.flush()

    seg_ids = [s.id for s in seg_rows]
    matched_rows = (
        session.execute(
            text(
                """
                SELECT s.id AS seg_id, d.id AS defect_id, d.cls, d.max_severity
                FROM road_segments s
                JOIN defects d ON ST_DWithin(d.geom::geography, s.geom::geography, :buf_m)
                WHERE s.id = ANY(:seg_ids)
                  AND d.status IN ('open', 'confirmed')
                  AND (
                        d.max_score >= :min_score
                        OR EXISTS (
                            SELECT 1 FROM observations o
                            WHERE o.defect_id = d.id
                              AND o.review_status IN ('accepted', 'relabeled')
                        )
                      )
                  AND EXISTS (SELECT 1 FROM observations o WHERE o.defect_id = d.id)
                """
            ),
            {"seg_ids": seg_ids, "buf_m": cfg.defect_buffer_m, "min_score": cfg.min_score},
        )
        .mappings()
        .all()
    )

    by_seg: dict[uuid.UUID, list[tuple[str, str]]] = {sid: [] for sid in seg_ids}
    for row in matched_rows:
        by_seg[row["seg_id"]].append((str(row["cls"]), str(row["max_severity"])))

    for seg_row in seg_rows:
        pairs = by_seg[seg_row.id]
        isp_val, isp_cls = compute_isp(pairs, seg_row.length_m, cfg)
        seg_row.isp = isp_val
        seg_row.isp_class = isp_cls
        seg_row.n_defects = len(pairs)

    session.execute(
        text(
            """
            UPDATE defects d
            SET segment_id = (
                SELECT s.id FROM road_segments s
                WHERE s.id = ANY(:seg_ids)
                  AND ST_DWithin(d.geom::geography, s.geom::geography, :buf_m)
                ORDER BY d.geom::geography <-> s.geom::geography
                LIMIT 1
            )
            WHERE d.segment_id IS NULL
              AND d.status IN ('open', 'confirmed')
              AND EXISTS (
                  SELECT 1 FROM road_segments s
                  WHERE s.id = ANY(:seg_ids)
                    AND ST_DWithin(d.geom::geography, s.geom::geography, :buf_m)
              )
            """
        ),
        {"seg_ids": seg_ids, "buf_m": cfg.defect_buffer_m},
    )


def _update_repaired_suspected(
    session: Session,
    *,
    current_inspection_id: uuid.UUID,
    repaired_radius_m: float = 10.0,
) -> None:
    """Flag defects covered by >= 2 later done inspections with no observation (RF-24)."""
    session.execute(
        text(
            """
            WITH candidate_defects AS (
                SELECT d.id AS did, MAX(oi.created_at) AS last_insp_created
                FROM defects d
                JOIN inspections curr ON curr.id = :curr_id
                JOIN observations o ON o.defect_id = d.id AND o.review_status <> 'rejected'
                JOIN frames f ON f.id = o.frame_id
                JOIN inspections oi ON oi.id = f.inspection_id
                WHERE d.status IN ('open', 'confirmed')
                  AND curr.track IS NOT NULL
                  AND ST_DWithin(d.geom::geography, curr.track::geography, :radius_m)
                GROUP BY d.id
            ),
            missed_counts AS (
                SELECT cd.did, COUNT(DISTINCT i.id) AS missed_count
                FROM candidate_defects cd
                JOIN defects d ON d.id = cd.did
                JOIN inspections i ON (i.status = 'done' OR i.id = :curr_id)
                WHERE i.track IS NOT NULL
                  AND cd.last_insp_created IS NOT NULL
                  AND i.created_at > cd.last_insp_created
                  AND ST_DWithin(d.geom::geography, i.track::geography, :radius_m)
                  AND NOT EXISTS (
                        SELECT 1 FROM observations o2
                        JOIN frames f2 ON f2.id = o2.frame_id
                        WHERE f2.inspection_id = i.id
                          AND o2.defect_id = cd.did
                          AND o2.review_status <> 'rejected'
                  )
                GROUP BY cd.did
            )
            UPDATE defects d
            SET status = 'repaired_suspected'
            FROM missed_counts mc
            WHERE d.id = mc.did
              AND mc.missed_count >= 2;
            """
        ),
        {"curr_id": current_inspection_id, "radius_m": repaired_radius_m},
    )


def _snap_defects_to_persistent_segments(
    session: Session,
    observed_defect_ids: set[uuid.UUID],
    snap_radius_m: float,
) -> None:
    if not observed_defect_ids:
        return
    session.execute(
        text(
            """
            UPDATE defects d
            SET segment_id = (
                SELECT s.id FROM road_segments s
                WHERE s.source IN ('osm', 'manual')
                  AND ST_DWithin(d.geom::geography, s.geom::geography, :snap_m)
                ORDER BY d.geom::geography <-> s.geom::geography
                LIMIT 1
            )
            WHERE EXISTS (SELECT 1 FROM road_segments WHERE source IN ('osm', 'manual'))
              AND d.id = ANY(:dids)
            """
        ),
        {"dids": list(observed_defect_ids), "snap_m": snap_radius_m},
    )


def finalize_inspection(
    session: Session,
    inspection_id: uuid.UUID,
    options: FinalizeOptions | None = None,
) -> InspectionORM:
    """Run intra-inspection dedup, historical merge, trajectory slicing, and ISP."""
    opts = options or FinalizeOptions()
    insp = session.get(InspectionORM, inspection_id)
    if insp is None:
        raise KeyError(f"Inspection not found: {inspection_id}")
    cfg = opts.isp_config or load_isp_config()

    dedup_coords = _load_frame_coords(session, inspection_id)
    obs_rows = _load_observation_rows(session, inspection_id)
    observed_defect_ids = _persist_clusters(session, obs_rows, opts)

    track_line = _resolve_track_linestring(session, insp, dedup_coords)
    session.flush()

    if track_line is not None:
        _rebuild_trajectory_segments(session, inspection_id, track_line, cfg)
        _update_repaired_suspected(
            session,
            current_inspection_id=inspection_id,
            repaired_radius_m=opts.repaired_radius_m,
        )

    _snap_defects_to_persistent_segments(session, observed_defect_ids, opts.osm_snap_radius_m)
    insp.status = "done"
    session.commit()
    session.refresh(insp)
    return insp
