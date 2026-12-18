# ADR 0007: Offline Unit Verification Gate vs. PostGIS Integration Workflow

- **Date:** 2026-12-18
- **Status:** Accepted

## Context

Spatial deduplication, GIST index queries, and inspection finalization SQL rely on PostgreSQL + PostGIS (`ST_DWithin`, `ST_MakeEnvelope`, lateral joins, `<->` KNN distance). Running `uv run poe check` offline on developer workstations or standard PR jobs cannot assume a live PostGIS daemon, while repository standards require `>= 80%` branch coverage on all of `src/asfalto/`.

## Decision

Configure `uv run poe test` to run `pytest -m "not integration and not slow and not gpu and not data" --cov` with `branch = true` and `fail_under = 80` across `src/asfalto/`, and run `@pytest.mark.integration` tests against a real `postgis/postgis:17-3.5` service in `.github/workflows/integration.yml`.

## Consequences

- `uv run poe check` runs deterministically in seconds without external database or network dependencies while meeting the 80% branch coverage bar.
- Full end-to-end PostGIS behavior (Alembic migrations, GIST queries, multi-pass merge, HITL flow) remains continuously verified in the dedicated integration CI workflow.
