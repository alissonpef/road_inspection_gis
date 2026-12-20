#!/usr/bin/env bash
# Wait until http://localhost:8000/ready returns HTTP 200 (PRD RNF-04 / A1.3 / A3.5).
set -euo pipefail

TIMEOUT="${1:-60}"
URL="${2:-http://localhost:8000/ready}"
DEADLINE=$(( $(date +%s) + TIMEOUT ))

while true; do
  if curl -sf "$URL" >/dev/null 2>&1; then
    echo "Ready: $URL"
    exit 0
  fi
  if [ "$(date +%s)" -ge "$DEADLINE" ]; then
    echo "Timeout after ${TIMEOUT}s waiting for $URL" >&2
    exit 1
  fi
  sleep 2
done
