# ADR 0003: Configurable Postgres Port Binding in Compose

- **Date:** 2026-12-14
- **Status:** Accepted (migrated from D05)

## Context

Developer workstations running a local PostgreSQL service on port `5432` experience port-binding conflicts when starting the `db` PostGIS container.

## Decision

Expose `"${POSTGRES_PORT:-5432}:5432"` in `docker/compose.yml` while keeping internal service-to-service connections on `db:5432` and keeping `5432` as the clean-machine default in `.env.example`.

## Consequences

- Zero configuration required on clean hosts or CI runners.
- Local developers with an existing PostgreSQL instance can set `POSTGRES_PORT=5433` in `.env` without modifying Compose files.
