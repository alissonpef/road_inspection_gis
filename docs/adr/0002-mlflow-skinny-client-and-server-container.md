# ADR 0002: Lightweight MLflow Client in Package and Full Server Container

- **Date:** 2026-12-14
- **Status:** Accepted (migrated from D02, D04)

## Context

The runtime API and CLI workflows only call `MlflowClient` and `mlflow.artifacts` for tracking and registry resolution, whereas full MLflow installs heavyweight HTTP server dependencies. In addition, MLflow 3.x with SQLAlchemy 2.x resolves `postgresql://` URIs to `psycopg` (v3) and validates `Host` headers across Docker Compose service names (`mlflow:5000`).

## Decision

Declare `mlflow-skinny` in `pyproject.toml` for the `asfalto` package and install full pinned `mlflow==3.18.1` with `psycopg[binary]==3.3.10` and `--allowed-hosts '*'` inside `docker/mlflow.Dockerfile`.

## Consequences

- Smaller API image, lower runtime RSS, and faster CI dependency installation.
- Internal Docker networking (`api -> mlflow:5000`) and host Postgres connectivity both work consistently.
