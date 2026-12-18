# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Standardized repository layout (`docker/compose.yml`, `configs/alembic.ini`, `src/asfalto/db/migrations/`, `third_party/ultralytics/`, `frontend/`).
- Consolidated tool configurations (`ruff`, `mypy --strict`, `pytest`, `coverage`, `vulture`, `deptry`, `poethepoet`) into `pyproject.toml`.
- Standardized API, database, and domain vocabulary (`isp_class`: `good | fair | poor`, `isp_definition`) to English with Alembic migration `0002_english_isp_and_indexes`.
- Eliminated N+1 queries in inspection finalization, added missing FK indexes, reused HTTP clients in Mapillary ingestion, and moved synchronous CPU/DB work out of async event loop handlers.
- Refactored `db/`, `ingest/`, `api/routers/`, `inference/adapters/`, and `frontend/` components into small single-purpose modules and eliminated global mutable caches and path traversal risks.
- Eliminated duplicate inference/overlay request in `LivePredict` by rendering bounding boxes on a client-side canvas.

### Added
- Standard root engineering files (`.python-version`, `.editorconfig`, `.gitattributes`, `.pre-commit-config.yaml`, `AGENTS.md`, `CLAUDE.md`, `.github/dependabot.yml`, `THIRD_PARTY_LICENSES.md`, `MODEL_CARD.md`).
- Fixed documentation set (`README.md`, `docs/architecture.md`, `docs/adr/0001..0007`, `docs/guides/datasets_and_models.md`).

### Removed
- Redundant root artifacts (`bundles_det.tar`, `dataset/`, `Makefile`, `ruff.toml`) and legacy spec/phase reports (`docs/PRD.md`, `docs/IMPLEMENTATION_PROMPT.md`, `docs/DECISIONS.md`, `docs/phase_reports/`).

## [0.1.0] - 2026-12-15

### Added
- Initial end-to-end road damage detection and georeferenced ISP platform (`asfalto`): FastAPI + ONNX Runtime inference, license guard, PostGIS spatial deduplication, HITL review workflow, MLflow tracking/registry, and Next.js + MapLibre GL JS dashboard.
