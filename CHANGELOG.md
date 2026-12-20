# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Standardized repository layout (`docker/compose.yml`, `configs/alembic.ini`, `src/asfalto/db/migrations/`, `third_party/ultralytics/`, `frontend/`).
- Consolidated tool configurations (`ruff`, `mypy --strict`, `pytest`, `coverage`, `vulture`, `deptry`, `import-linter`, `poethepoet`) into `pyproject.toml`.
- Standardized API, database, and domain vocabulary (`isp_class`: `good | fair | poor`, `isp_definition`) to English with Alembic migration `0002_english_isp_and_indexes`.
- Eliminated N+1 queries in inspection finalization, added missing FK indexes, reused HTTP clients in Mapillary ingestion, and moved synchronous CPU/DB work out of async event loop handlers.
- Refactored `db/`, `ingest/`, `api/routers/`, `inference/adapters/`, and `frontend/` components into small single-purpose modules and eliminated global mutable caches and path traversal risks.
- Eliminated duplicate inference/overlay request in `LivePredict` by rendering bounding boxes on a client-side canvas.
- Renamed catch-all modules `src/asfalto/api/helpers.py` to `responses.py` and `src/asfalto/schemas/common.py` to `primitives.py`.
- Removed unused direct `train` optional dependencies (`albumentations`, `matplotlib`, `pycocotools`, `scikit-learn`, `torchvision`) and their `DEP002` ignores.
- Removed placeholder author email from `pyproject.toml` and replaced the dead `uv run poe seed` hint in `pt-BR.ts` with `uv run python -m asfalto.ingest.seed`.
- Extracted remaining hardcoded PT-BR UI copy from `layout.tsx`, `page.tsx`, `DefectDrawer.tsx`, and `ReviewQueue.tsx` into `frontend/src/lib/locales/pt-BR.ts`.
- Translated demo route metadata in `configs/demo/route_demo.geojson` to English.

### Fixed
- Normalized CRLF line endings and added missing trailing newlines to XML/GPX test fixtures; marked shell scripts executable (`100755`).
- Fixed Node 22 + jsdom `Blob`/`FormData` cross-realm failure in `frontend/src/__tests__/LivePredict.test.tsx`.

### Added
- Standard root engineering files (`.python-version`, `.editorconfig`, `.gitattributes`, `.pre-commit-config.yaml`, `.github/dependabot.yml`, `SECURITY.md`, `THIRD_PARTY_LICENSES.md`, `MODEL_CARD.md`).
- Fixed documentation set (`README.md`, `docs/architecture.md`, `docs/adr/0001..0008`, `docs/guides/datasets_and_models.md`), including ADR 0008 documenting Git LFS tracking and `AGPL-3.0` disclosure for `models/detectors/yolo26s/model.onnx`.
- Architecture boundary enforcement via `import-linter` wired into `poe lint`.

### Removed
- Redundant root artifacts (`bundles_det.tar`, `dataset/`, `Makefile`, `ruff.toml`) and legacy spec/phase reports (`docs/PRD.md`, `docs/IMPLEMENTATION_PROMPT.md`, `docs/DECISIONS.md`, `docs/phase_reports/`).

## [0.1.0] - 2026-12-15

### Added
- Initial end-to-end road damage detection and georeferenced ISP platform (`asfalto`): FastAPI + ONNX Runtime inference, license guard, PostGIS spatial deduplication, HITL review workflow, MLflow tracking/registry, and Next.js + MapLibre GL JS dashboard.
