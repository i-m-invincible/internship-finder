import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

from app.api.body_limit import BodyLimit
from app.api.routes import router
from app.runtime import free_launch
from app.worker import ingest

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not (free_launch() and os.getenv("AUTO_INGEST") == "1"):
        yield
        return
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        ingest.run,
        "interval",
        hours=6,
        next_run_time=datetime.now(UTC),
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Conversational Internship Finder", lifespan=lifespan)
app.add_middleware(BodyLimit)
app.include_router(router)


@app.middleware("http")
async def prevent_api_caching(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


frontend = Path(
    os.getenv(
        "FRONTEND_DIST", str(Path(__file__).resolve().parents[2] / "frontend/out")
    )
)
if (frontend / "index.html").is_file():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")


@app.exception_handler(RequestValidationError)
async def invalid_request(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # FastAPI's default validation payload can echo submitted resume text.
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.exception_handler(sa.exc.SQLAlchemyError)
async def unavailable_database(request: Request, exc: Exception) -> JSONResponse:
    logger.warning(
        "Database operation failed for %s %s", request.method, request.url.path
    )
    return JSONResponse({"detail": "Database is unavailable"}, status_code=503)
