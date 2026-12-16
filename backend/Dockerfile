# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS base
WORKDIR /srv/backend
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/srv/models \
    UV_HTTP_TIMEOUT=300 \
    UV_CONCURRENT_DOWNLOADS=4
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /srv/models /srv/uploads \
    && chown -R app:app /srv/models /srv/uploads
COPY pyproject.toml uv.lock ./

# Development image: includes Pytest and Ruff. Used by scripts/verify.py.
FROM base AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --extra embeddings
# The code folder is read-only for the app user, so tools keep their caches elsewhere.
ENV RUFF_CACHE_DIR=/tmp/ruff
COPY . .
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Runtime image: no development tools.
FROM base AS runtime
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra embeddings
COPY . .
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
