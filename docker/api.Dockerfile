FROM python:3.12.16-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12.16-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 asfalto \
    && useradd --system --uid 10001 --gid 10001 --create-home asfalto

WORKDIR /app

COPY --from=builder --chown=asfalto:asfalto /app/.venv /app/.venv
COPY --chown=asfalto:asfalto src ./src
COPY --chown=asfalto:asfalto configs ./configs
COPY --chown=asfalto:asfalto tests/fixtures/onnx ./tests/fixtures/onnx
COPY docker/api-entrypoint.sh /usr/local/bin/api-entrypoint.sh

RUN sed -i 's/\r$//' /usr/local/bin/api-entrypoint.sh \
    && chmod +x /usr/local/bin/api-entrypoint.sh \
    && mkdir -p /data/frames /models/cache \
    && chown -R asfalto:asfalto /data /models

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=5 \
    CMD ["curl", "-sf", "http://localhost:8000/health"]

ENTRYPOINT ["/usr/local/bin/api-entrypoint.sh"]
