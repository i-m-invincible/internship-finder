import logging

import sqlalchemy as sa
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.body_limit import BodyLimit
from app.api.routes import router

logger = logging.getLogger(__name__)
app = FastAPI(title="Conversational Internship Finder")
app.add_middleware(BodyLimit)
app.include_router(router)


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
