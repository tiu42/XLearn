# AI Service and Content Worker (10.7): one image, two commands.
#   docker build -f infra/docker/ai.Dockerfile -t xlearn-ai .
#   Service: uvicorn xlearn_ai.main:app --host 0.0.0.0 --port 8000 (default)
#   Worker:  python -m xlearn_ai.worker
# FFmpeg transcodes uploaded videos, LibreOffice turns PPTX slides into images (UC-16).
# No Chromium: AI videos (UC-18) were cut on 22/12/2026.
FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/shared/pyproject.toml shared/pyproject.toml
COPY backend/core/pyproject.toml core/pyproject.toml
COPY backend/ai/pyproject.toml ai/pyproject.toml
RUN uv sync --frozen --no-dev --package xlearn-ai --no-install-workspace
COPY backend/shared shared
COPY backend/ai ai
RUN uv sync --frozen --no-dev --package xlearn-ai

FROM python:3.12-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libreoffice-impress fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home --home-dir /home/xlearn xlearn
WORKDIR /app/backend
COPY --from=build --chown=xlearn /app/backend /app/backend
ENV PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 XL_ENV=production HOME=/home/xlearn
USER xlearn
EXPOSE 8000
CMD ["uvicorn", "xlearn_ai.main:app", "--host", "0.0.0.0", "--port", "8000"]
