"""Integration test verifying PostGIS GIST spatial index usage on Q1 (RNF-08 / A1.7)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from asfalto.db.session import get_engine

pytestmark = pytest.mark.integration


def test_spatial_index_used() -> None:
    """EXPLAIN on normative Query Q1 must use `ix_defects_geom` (Index/Bitmap Index Scan)."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE reviews, observations, defects, road_segments, "
                "frames, inspections, jobs RESTART IDENTITY CASCADE"
            )
        )
        # Insert 5,000 synthetic defects spread across Brazil so a small bbox is highly selective
        conn.execute(
            text(
                """
                INSERT INTO defects (
                    cls, super_cls, geom, status, max_severity, max_score,
                    n_observations, is_synthetic
                )
                SELECT
                    'pothole',
                    'pothole',
                    ST_SetSRID(
                        ST_MakePoint(
                            -50.0 + (g % 100) * 0.05,
                            -25.0 + (g / 100) * 0.05
                        ),
                        4326
                    ),
                    'open',
                    'medium',
                    0.8,
                    1,
                    true
                FROM generate_series(1, 5000) AS g
                """
            )
        )
        conn.execute(text("ANALYZE defects"))

        plan_rows = (
            conn.execute(
                text(
                    """
                EXPLAIN
                SELECT id, cls, status, max_severity, max_score, n_observations,
                       last_seen_at, ST_AsGeoJSON(geom)::json AS geometry
                FROM defects
                WHERE geom && ST_MakeEnvelope(-46.70, -23.60, -46.60, -23.50, 4326)
                  AND status <> 'rejected'
                LIMIT 5000
                """
                )
            )
            .scalars()
            .all()
        )

    plan_text = "\n".join(plan_rows)
    assert "ix_defects_geom" in plan_text, f"Expected GIST index scan, got:\n{plan_text}"
