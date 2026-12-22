# Core API and Core Worker (10.7): one image, two commands.
#   docker build -f infra/docker/api.Dockerfile -t xlearn-core .
#   API:    uvicorn xlearn_core.main:app --host 0.0.0.0 --port 8080 (default)
#   Worker: python -m xlearn_core.worker
FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
# Dependencies first, so code changes reuse the layer.
COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/shared/pyproject.toml shared/pyproject.toml
COPY backend/core/pyproject.toml core/pyproject.toml
COPY backend/ai/pyproject.toml ai/pyproject.toml
RUN uv sync --frozen --no-dev --package xlearn-core --no-install-workspace
COPY backend/shared shared
COPY backend/core core
COPY backend/db db
# Workspace members stay editable: settings find backend/ from their source path.
RUN uv sync --frozen --no-dev --package xlearn-core

FROM python:3.12-slim-bookworm
RUN useradd --system --uid 10001 --home /app xlearn
WORKDIR /app/backend
COPY --from=build --chown=xlearn /app/backend /app/backend
ENV PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 XL_ENV=production
USER xlearn
EXPOSE 8080
CMD ["uvicorn", "xlearn_core.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
