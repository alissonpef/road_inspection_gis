"""Benchmark PostGIS bbox query Q1 on 100,000 synthetic defects."""

from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np
from sqlalchemy import Connection, text

from asfalto.db.session import get_engine


def _seed_synthetic_defects(conn: Connection, n_defects: int) -> None:
    conn.execute(text("DELETE FROM defects WHERE is_synthetic = true"))
    conn.execute(
        text(
            """
            INSERT INTO defects (
                cls, super_cls, geom, status, max_severity, max_score,
                n_observations, is_synthetic
            )
            SELECT
                CASE (g % 4)
                    WHEN 0 THEN 'pothole'
                    WHEN 1 THEN 'crack_alligator'
                    WHEN 2 THEN 'crack_longitudinal'
                    ELSE 'crack_transverse'
                END,
                CASE WHEN (g % 4) = 0 THEN 'pothole' ELSE 'crack' END,
                ST_SetSRID(
                    ST_MakePoint(
                        -52.0 + ((g::bigint * 7919) % 10000) * 0.001,
                        -28.0 + ((g::bigint * 104729) % 10000) * 0.001
                    ),
                    4326
                ),
                'open',
                'medium',
                0.75,
                1,
                true
            FROM generate_series(1, :n) AS g
            """
        ),
        {"n": n_defects},
    )
    conn.execute(text("ANALYZE defects"))


def _check_gist_plan(conn: Connection) -> bool:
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
    return "ix_defects_geom" in "\n".join(plan_rows)


def _measure_bbox_queries(conn: Connection, n_queries: int) -> list[float]:
    query = text(
        """
        SELECT id, cls, status, max_severity, max_score, n_observations,
               last_seen_at, ST_AsGeoJSON(geom)::json AS geometry
        FROM defects
        WHERE geom && ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
          AND status <> 'rejected'
        LIMIT 5000
        """
    )
    for _ in range(5):
        conn.execute(
            query,
            {"min_lon": -46.70, "min_lat": -23.60, "max_lon": -46.60, "max_lat": -23.50},
        ).all()

    latencies_ms: list[float] = []
    rng = np.random.default_rng(42)
    for _ in range(n_queries):
        lon0 = float(rng.uniform(-51.5, -42.5))
        lat0 = float(rng.uniform(-27.5, -18.5))
        t0 = time.perf_counter()
        conn.execute(
            query,
            {"min_lon": lon0, "min_lat": lat0, "max_lon": lon0 + 0.15, "max_lat": lat0 + 0.15},
        ).all()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    return latencies_ms


def run_spatial_benchmark(n_defects: int = 100_000, n_queries: int = 50) -> dict[str, object]:
    """Populate `n_defects`, run ANALYZE, verify GIST scan, and measure p50/p95 bbox latency."""
    engine = get_engine()
    with engine.begin() as conn:
        _seed_synthetic_defects(conn, n_defects)
        uses_gist = _check_gist_plan(conn)
        latencies_ms = _measure_bbox_queries(conn, n_queries)
        conn.execute(text("DELETE FROM defects WHERE is_synthetic = true"))

    latencies_arr = np.array(latencies_ms, dtype=np.float64)
    return {
        "n": n_defects,
        "queries": n_queries,
        "p50_ms": round(float(np.percentile(latencies_arr, 50)), 2),
        "p95_ms": round(float(np.percentile(latencies_arr, 95)), 2),
        "uses_gist": uses_gist,
    }


def main() -> None:
    """CLI entrypoint for PostGIS spatial query benchmarking."""
    parser = argparse.ArgumentParser(description="Benchmark PostGIS GIST spatial query.")
    parser.add_argument("--n", type=int, default=100_000)
    parser.add_argument("--queries", type=int, default=50)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    res = run_spatial_benchmark(n_defects=args.n, n_queries=args.queries)
    if args.as_json:
        sys.stdout.write(json.dumps(res) + "\n")
    else:
        sys.stdout.write(
            f"n={res['n']} p50_ms={res['p50_ms']} p95_ms={res['p95_ms']} "
            f"uses_gist={res['uses_gist']}\n"
        )


if __name__ == "__main__":
    main()
