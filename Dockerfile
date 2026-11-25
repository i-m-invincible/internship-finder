FROM node:24-bookworm-slim AS web
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run check && npm run build

FROM ghcr.io/astral-sh/uv:0.11.2 AS uv

FROM python:3.14.6-slim-bookworm AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never PATH="/app/.venv/bin:$PATH" FRONTEND_DIST=/app/frontend
WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY backend/app ./app
COPY --from=web /src/dist ./frontend
RUN useradd --system --create-home --uid 10001 internship
USER internship

EXPOSE 8000
CMD ["sh", "-ec", "if [ \"${MIGRATE_ON_START:-0}\" = 1 ]; then DATABASE_URL=\"${MIGRATION_DATABASE_URL:-$DATABASE_URL}\" python -m alembic -c app/db/alembic.ini upgrade head; fi; exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers \"${WEB_CONCURRENCY:-1}\""]
