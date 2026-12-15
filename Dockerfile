FROM node:24-bookworm-slim AS web
WORKDIR /src
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund
COPY frontend/ .
ARG NEXT_PUBLIC_DEMO_ONLY=false
RUN case "$NEXT_PUBLIC_DEMO_ONLY" in true|false) ;; *) exit 1 ;; esac \
    && npm run lint && npm run build \
    && printf %s "$NEXT_PUBLIC_DEMO_ONLY" > /src/demo-mode

FROM ghcr.io/astral-sh/uv:0.11.2 AS uv

FROM python:3.14.6-slim-bookworm AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never PATH="/app/.venv/bin:$PATH" FRONTEND_DIST=/app/frontend
WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY backend/app ./app
COPY --from=web /src/out ./frontend
COPY --from=web /src/demo-mode ./demo-mode
RUN useradd --system --create-home --uid 10001 internship
USER internship

EXPOSE 8000
CMD ["sh", "app/start.sh"]
