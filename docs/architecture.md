# Architecture

`asfalto` is a georeferenced road-damage inspection platform combining ONNX Runtime object detection, PostGIS spatial deduplication, Pavement Health Index (ISP) computation, and Human-in-the-Loop (HITL) review.

## Module Map

| Package | Responsibility | Notes |
| --- | --- | --- |
| `src/asfalto/config.py` | Typed `pydantic-settings` (`Settings`) loaded from `.env` / env vars | Single source of runtime configuration |
| `src/asfalto/schemas/` | Strict Pydantic v2 contracts (`primitives`, `inference`, `inspection`, `review`, `geojson`, `model_card`) | Validated at API and bundle boundaries |
| `src/asfalto/quality/` & `src/asfalto/privacy/` | Frame quality gate (blur, brightness, saturation) and privacy anonymization (`roi_crop`, `egoblur`) | Runs before frame persistence |
| `src/asfalto/inference/` | ONNX Runtime session + license guard (`session.py`), detector adapters (`rfdetr`, `dfine`, `yolo_e2e`, `canonical`), `InferencePipeline` | Core runtime never imports `training/` or `ultralytics` |
| `src/asfalto/geo/` | UTM projections, EXIF GPS extraction, GPX sampling, synthetic routes, clustering (`dedup.py`), `isp.py`, OSM GeoJSON import | `shapely` + `pyproj` |
| `src/asfalto/db/` | SQLAlchemy models, PostGIS queries (`defects_repo`, `inspections_repo`), inspection finalization (`finalize.py`), Alembic migrations | Spatial indexes + KNN/lateral queries |
| `src/asfalto/ingest/` | Frame persistence (`frame_service`), MP4+GPX video worker (`video`), Mapillary client (`mapillary`), demo seeding (`seed`) | Uses `geo`, `inference`, `db`, `privacy` |
| `src/asfalto/api/` | FastAPI app (`main.py`), `deps.py`, `errors.py`, `responses.py`, `logging.py`, `metrics.py`, routers under `api/routers/` | Thin HTTP edges delegating to domain/repo |
| `src/asfalto/data/` | Dataset downloads, XML/mask conversion, pHash anti-leakage splits, manifest hashing & validation | Offline pipeline only |
| `src/asfalto/training/`, `eval/`, `export/`, `mlops/`, `bench/` | Offline training, ONNX export/quantization/parity, MLflow registry, and benchmarks | Never imported by runtime API handlers |
| `frontend/` | Next.js + MapLibre GL JS console (`RoadMap`, `DefectDrawer`, `ReviewQueue`, `LivePredict`) | Exception to `web/` via ADR 0006 |

## Dependency Direction

1. **Boundaries (`api/routers/`, CLI entry points, `frontend/`)** parse/validate inputs via `schemas/` and call inward to services/repositories.
2. **Domain & Geo (`schemas/`, `geo/`, `quality/`, `privacy/`)** remain pure with respect to HTTP and database frameworks.
3. **Runtime vs. Training Separation:** `api/`, `inference/`, and `ingest/` never import `asfalto.training`, `torch`, `rfdetr`, or `third_party/ultralytics/` at runtime (`ALLOW_AGPL=false` by default).

## End-to-End Data Flow

```
Image / Video + GPX / Mapillary
  └─> Quality Gate (blur, brightness) + Privacy Transform (roi_crop / egoblur)
        └─> ONNX InferencePipeline (license-guarded) ─> Detections + Severity
              └─> Frame & Observation Persistence (PostGIS SRID 4326)
                    └─> Finalize Inspection:
                          1. Intra-inspection spatio-temporal clustering (ST/UTM)
                          2. Cross-inspection defect merge within 5 m (GIST KNN)
                          3. 50 m trajectory/OSM slicing & ISP calculation (0–100: good/fair/poor)
                          4. Repaired-defect check & HITL Review Queue ─> COCO ZIP export
```
