FROM nvidia/cuda:13.5.1-cudnn-runtime-ubuntu22.04

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3.12 python3.12-venv curl libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 asfalto \
    && useradd --system --uid 10001 --gid 10001 --create-home asfalto

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

WORKDIR /app

COPY --chown=asfalto:asfalto pyproject.toml uv.lock README.md LICENSE ./
COPY --chown=asfalto:asfalto src ./src
COPY --chown=asfalto:asfalto configs ./configs
COPY --chown=asfalto:asfalto tests/fixtures/onnx ./tests/fixtures/onnx
COPY docker/api-entrypoint.sh /usr/local/bin/api-entrypoint.sh

RUN sed -i 's/\r$//' /usr/local/bin/api-entrypoint.sh \
    && chmod +x /usr/local/bin/api-entrypoint.sh \
    && uv sync --locked --no-dev --extra gpu --no-editable \
    && mkdir -p /data/frames /models/cache \
    && chown -R asfalto:asfalto /app /data /models

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD ["curl", "-sf", "http://localhost:8000/health"]

ENTRYPOINT ["/usr/local/bin/api-entrypoint.sh"]
