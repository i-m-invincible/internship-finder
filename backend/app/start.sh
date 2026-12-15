#!/bin/sh
set -eu
mode=$(cat /app/demo-mode)
if [ "$mode" != "${NEXT_PUBLIC_DEMO_ONLY:-false}" ]; then
    echo 'Preview setting differs from the export. Rebuild the image.' >&2
    exit 1
fi
case "$mode" in
    true)
        exec uvicorn app.preview:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --no-access-log
        ;;
    false)
        if [ "${MIGRATE_ON_START:-0}" = 1 ]; then
            DATABASE_URL="${MIGRATION_DATABASE_URL:-$DATABASE_URL}" python -m alembic -c app/db/alembic.ini upgrade head
        fi
        unset MIGRATION_DATABASE_URL
        exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WEB_CONCURRENCY:-1}" --no-access-log
        ;;
    *) exit 1 ;;
esac
