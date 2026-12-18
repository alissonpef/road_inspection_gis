"""Import persistent OSM/manual GeoJSON road segments into PostGIS."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Literal

from geoalchemy2.elements import WKTElement
from shapely.geometry import LineString, MultiLineString, shape
from sqlalchemy import text
from sqlalchemy.orm import Session

from asfalto.config import get_settings
from asfalto.db.models import RoadSegmentORM
from asfalto.db.session import make_session_factory
from asfalto.geo.isp import split_linestring_segments

logger = logging.getLogger(__name__)


def _iter_linestrings(features: list[dict[str, Any]]) -> list[LineString]:
    lines: list[LineString] = []
    for feat in features:
        geom = shape(feat.get("geometry", feat))
        if isinstance(geom, LineString):
            lines.append(geom)
        elif isinstance(geom, MultiLineString):
            lines.extend(geom.geoms)
    return lines


def import_geojson_segments(
    session: Session,
    geojson_path: Path,
    *,
    source: Literal["osm", "manual"] = "osm",
    segment_length_m: float = 50.0,
    snap_radius_m: float | None = None,
) -> int:
    """Import GeoJSON LineStrings into `road_segments` and snap existing defects."""
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    features = data.get("features", []) if data.get("type") == "FeatureCollection" else [data]
    radius_m = snap_radius_m if snap_radius_m is not None else get_settings().osm_snap_radius_m

    rows: list[RoadSegmentORM] = []
    for line in _iter_linestrings(features):
        for seq_idx, (seg_line, length_m) in enumerate(
            split_linestring_segments(line, segment_length_m=segment_length_m)
        ):
            rows.append(
                RoadSegmentORM(
                    inspection_id=None,
                    source=source,
                    seq=seq_idx,
                    geom=WKTElement(seg_line.wkt, srid=4326),
                    length_m=length_m,
                )
            )

    if rows:
        session.add_all(rows)
        session.flush()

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
            WHERE EXISTS (
                SELECT 1 FROM road_segments s
                WHERE s.source IN ('osm', 'manual')
                  AND ST_DWithin(d.geom::geography, s.geom::geography, :snap_m)
            )
            """
        ),
        {"snap_m": radius_m},
    )
    session.commit()
    logger.info("Imported %d persistent %s segments from %s", len(rows), source, geojson_path)
    return len(rows)


def main() -> None:
    """CLI entrypoint for importing GeoJSON segments."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Import OSM/manual GeoJSON segments into PostGIS.")
    parser.add_argument("geojson", type=Path)
    parser.add_argument("--source", choices=["osm", "manual"], default="osm")
    parser.add_argument("--segment-length-m", type=float, default=50.0)
    args = parser.parse_args()

    factory = make_session_factory()
    with factory() as session:
        count = import_geojson_segments(
            session,
            args.geojson,
            source=args.source,
            segment_length_m=args.segment_length_m,
        )
    sys.stdout.write(f"imported_segments={count} OK\n")


if __name__ == "__main__":
    main()
