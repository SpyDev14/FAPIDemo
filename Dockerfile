FROM python:3.13-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.8.22

COPY pyproject.toml uv.lock ./

# ---- Dev ----
FROM base AS dev

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

COPY alembic.ini .
COPY alembic ./alembic
COPY tests ./tests
COPY app ./app

# ---- Prod builder: компилирует psycopg2 из исходников ----
FROM base AS prod-builder

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc libpq-dev python3-dev && \
    rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-default-groups --group prod --no-install-project \
    --no-binary-package psycopg2

# ---- Prod runtime: без компилятора, только libpq5 ----
FROM python:3.13-slim-bookworm AS prod

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends libpq5 curl && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.8.22

COPY --from=prod-builder /app/.venv /app/.venv

RUN useradd --create-home --uid 1000 appuser

COPY --chown=appuser:appuser alembic.ini .
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser app ./app

USER appuser

EXPOSE 8000
