#!/usr/bin/env bash
set -euo pipefail

echo "Running Alembic migrations..."
alembic -c configs/alembic.ini upgrade head

echo "Starting asfalto API server..."
exec uvicorn asfalto.api.main:app --host 0.0.0.0 --port 8000
