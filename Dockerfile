# SPDX-License-Identifier: GPL-2.0-only
# Imagen multi-stage endurecida para ecoflow-reader (non-root, lockfile estricto, digest inmutable)

FROM sinfallas/base-python-uv:3.15@sha256:74c174a5e7f7eaa76a37f76e299ef0262e072e2c892b15fd4b4273c6f7a6175d AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

WORKDIR /app

# Etapa de desarrollo y pruebas (incluye extras dev desde uv.lock)
FROM base AS test
USER root
RUN mkdir -p /opt/venv /app && chown -R appuser:appgroup /opt/venv /app
USER appuser
COPY --chown=appuser:appgroup pyproject.toml uv.lock README.md LICENSE ./
COPY --chown=appuser:appgroup src ./src
RUN uv sync --frozen --all-extras --no-cache
COPY --chown=appuser:appgroup tests ./tests
ENTRYPOINT []
CMD ["pytest", "-m", "not integration", "-v"]

# Etapa de runtime mínimo (sin dependencias dev)
FROM base AS runtime
USER root
RUN mkdir -p /opt/venv /app && chown -R appuser:appgroup /opt/venv /app
USER appuser
COPY --chown=appuser:appgroup pyproject.toml uv.lock README.md LICENSE ./
COPY --chown=appuser:appgroup src ./src
RUN uv sync --frozen --no-dev --no-cache
ENTRYPOINT ["ecoflow-cli"]
