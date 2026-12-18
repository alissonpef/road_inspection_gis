# ADR 0004: MLflow Metric Name Sanitization

- **Date:** 2026-12-14
- **Status:** Accepted (migrated from D06)

## Context

Evaluation bundles store F1 at IoU/score threshold as `val_f1@0.5` in `metrics.json`, which MLflow 3.x rejects because `@` is disallowed in metric keys (`INVALID_PARAMETER_VALUE`).

## Decision

Preserve `val_f1@0.5` inside immutable bundle `metrics.json` archives, sanitize `@` to `_at_` via `asfalto.mlops.tracking.sanitize_metric_name` when logging to MLflow, and accept both keys in `asfalto.eval.report`.

## Consequences

- Stable bundle schemas paired with reliable MLflow metric logging and cross-run comparison reports.
