import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated
from uuid import UUID, uuid4

import jwt
import sqlalchemy as sa
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from app.agent.store import user_for_subject
from app.db.session import database
from app.runtime import free_launch

STUDENT_COOKIE = "internship_student"
BROWSER_ISSUER = "urn:internship-finder:browser"
BROWSER_AUDIENCE = "internship-student-session"
BROWSER_SESSION_AGE = timedelta(days=30)


def browser_key() -> str | None:
    key = os.getenv("BROWSER_SESSION_SECRET", "")
    return key if free_launch() and len(key.encode()) >= 32 else None


def browser_student(request: Request, key: str) -> UUID | None:
    token = request.cookies.get(STUDENT_COOKIE, "")
    if not token or len(token) > 1024:
        return None
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["HS256"],
            issuer=BROWSER_ISSUER,
            audience=BROWSER_AUDIENCE,
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
        return UUID(claims["sub"])
    except (PyJWTError, ValueError):
        return None


def check_browser_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    host = request.url.netloc
    allowed = {f"https://{host}", f"http://{host}"}
    frontend = os.getenv("FRONTEND_ORIGIN", "").rstrip("/")
    if frontend.startswith("https://"):
        allowed.add(frontend)
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"} or (
        origin and origin not in allowed
    ):
        raise HTTPException(403, "Open the internship finder to manage your session")


def secure_browser_cookie(request: Request) -> bool:
    return request.url.hostname not in {"localhost", "127.0.0.1", "::1"}


def issue_browser_session(request: Request, response: Response, key: str) -> UUID:
    subject = browser_student(request, key) or uuid4()
    token = jwt.encode(
        {
            "sub": str(subject),
            "exp": datetime.now(UTC) + BROWSER_SESSION_AGE,
            "iss": BROWSER_ISSUER,
            "aud": BROWSER_AUDIENCE,
        },
        key,
        algorithm="HS256",
    )
    response.set_cookie(
        STUDENT_COOKIE,
        token,
        max_age=int(BROWSER_SESSION_AGE.total_seconds()),
        secure=secure_browser_cookie(request),
        httponly=True,
        samesite="strict",
    )
    return subject


def get_engine() -> sa.Engine:
    try:
        return database()
    except (KeyError, ValueError, sa.exc.ArgumentError) as exc:
        raise HTTPException(503, "Database is unavailable") from exc


@lru_cache
def jwks(url: str) -> PyJWKClient:
    return PyJWKClient(url, timeout=3)


Engine = Annotated[sa.Engine, Depends(get_engine)]


def authenticated_user(
    request: Request,
    authorization: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
    engine: Engine,
) -> UUID:
    unauthorized = HTTPException(
        401, "A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
    )
    if authorization is None:
        key = browser_key()
        subject_id = browser_student(request, key) if key else None
        if subject_id is None:
            raise unauthorized
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            check_browser_origin(request)
        with engine.begin() as conn:
            return user_for_subject(conn, BROWSER_ISSUER, str(subject_id))
    try:
        issuer = os.environ["AUTH_ISSUER"]
        audience = os.environ["AUTH_AUDIENCE"]
        key_url = os.environ["AUTH_JWKS_URL"]
    except KeyError as exc:
        raise HTTPException(503, "Authentication is unavailable") from exc

    token = authorization.credentials
    if len(token) > 8192:
        raise unauthorized
    try:
        signing_key = jwks(key_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["sub", "exp", "aud", "iss"]},
        )
    except PyJWKClientConnectionError as exc:
        raise HTTPException(503, "Authentication is unavailable") from exc
    except PyJWTError as exc:
        raise unauthorized from exc
    subject = claims["sub"]
    if not subject.strip() or len(subject) > 255:
        raise unauthorized
    with engine.begin() as conn:
        return user_for_subject(conn, issuer, subject)


AuthenticatedUser = Annotated[UUID, Depends(authenticated_user)]
