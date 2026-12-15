"""Public fictional export. Never import the student API or start workers here."""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint


def preview(root: Path) -> FastAPI:
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @site.middleware("http")
    async def guard(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method not in {"GET", "HEAD"}:
            return Response(status_code=405, headers={"Allow": "GET, HEAD"})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        )
        if not request.url.path.startswith("/_next/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @site.get("/api/health")
    def health() -> dict[str, str]:
        if not (root / "index.html").is_file() or not (root / "_next/static").is_dir():
            raise HTTPException(503, "Missing portfolio export")
        return {"status": "ok", "catalogue": "fictional"}

    site.mount("/", StaticFiles(directory=root, html=True, check_dir=False))
    return site


app = preview(Path(os.getenv("FRONTEND_DIST", "/app/frontend")))
