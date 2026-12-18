# ADR 0006: `frontend/` Directory Name and English API/Database Contracts

- **Date:** 2026-12-18
- **Status:** Accepted

## Context

The repository standardization baseline recommends `web/` for Next.js frontends and English across all code, database schemas, and documentation, while allowing localized end-user UI copy in dedicated resource files. Previously, segment ISP classification exposed Portuguese keys (`bom`, `regular`, `ruim`) in the API/DB and embedded pt-BR UI strings throughout TypeScript components.

## Decision

1. Retain `frontend/` as the top-level frontend workspace directory (explicitly approved repository exception to `web/`).
2. Migrate all database values, Alembic migrations (`0002_english_isp_and_indexes`), Pydantic schemas, and TypeScript domain types (`isp_class`: `"good" | "fair" | "poor"`) to English.
3. Isolate user-facing Brazilian Portuguese UI strings cleanly inside `frontend/src/lib/locales/pt-BR.ts`.

## Consequences

- Clean English backend/API/database contract aligned with the multi-repo engineering standard.
- Frontend tooling (`poe check`, `docker/frontend.Dockerfile`, `.github/workflows/ci.yml`, `.gitignore`) uniformly targets `frontend/`.
