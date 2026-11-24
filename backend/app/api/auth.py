import os
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
import sqlalchemy as sa
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from app.agent.store import user_for_subject
from app.db.session import database


def get_engine() -> sa.Engine:
    try:
        return database()
    except (KeyError, sa.exc.ArgumentError) as exc:
        raise HTTPException(503, "Database is unavailable") from exc


@lru_cache
def jwks(url: str) -> PyJWKClient:
    return PyJWKClient(url, timeout=3)


Engine = Annotated[sa.Engine, Depends(get_engine)]


def authenticated_user(
    authorization: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
    engine: Engine,
) -> UUID:
    unauthorized = HTTPException(
        401, "A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
    )
    if authorization is None:
        raise unauthorized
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
