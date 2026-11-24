import asyncio
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import rsa
from embedded_postgres import get_server
from sqlalchemy.engine import URL, make_url

from app import search
from app.api import auth
from app.db.models import Internship
from app.main import app

ALEMBIC_CONFIG = Path(__file__).resolve().parents[1] / "app/db/alembic.ini"
ISSUER = "https://identity.example.org"
AUDIENCE = "internship-finder"
FIND_URL = "/api/internships/search"


@contextmanager
def postgres_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[URL]:
    configured = os.getenv("TEST_DATABASE_URL")
    if configured:
        yield make_url(configured).set(drivername="postgresql+psycopg")
        return
    folder = tmp_path_factory.mktemp("postgres") / "data"
    with get_server(folder, cleanup_mode="delete") as server:
        yield make_url(server.get_uri("postgres")).set(drivername="postgresql+psycopg")


@pytest.fixture(scope="session")
def database_engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sa.Engine]:
    with postgres_url(tmp_path_factory) as url:
        name = f"internship_test_{uuid4().hex}"
        admin = sa.create_engine(
            url, isolation_level="AUTOCOMMIT", hide_parameters=True
        )
        try:
            with admin.connect() as conn:
                conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
            engine = sa.create_engine(url.set(database=name), hide_parameters=True)
            try:
                with pytest.MonkeyPatch.context() as settings:
                    settings.setenv(
                        "DATABASE_URL", engine.url.render_as_string(hide_password=False)
                    )
                    command.upgrade(Config(str(ALEMBIC_CONFIG)), "head")
                yield engine
            finally:
                engine.dispose()
                with admin.connect() as conn:
                    conn.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
        finally:
            admin.dispose()


@pytest.fixture
def db(database_engine: sa.Engine) -> sa.Engine:
    with database_engine.begin() as conn:
        conn.exec_driver_sql("TRUNCATE internships, users CASCADE")
    return database_engine


@pytest.fixture
def api(db: sa.Engine, monkeypatch: pytest.MonkeyPatch) -> "ApiClient":
    monkeypatch.setattr(search, "query_vector", lambda _: None)
    monkeypatch.setitem(app.dependency_overrides, auth.get_engine, lambda: db)
    return ApiClient()


class ApiClient:
    def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        async def send() -> httpx.Response:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="https://test.local",
            ) as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(send())

    def get(self, path: str, **kwargs) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> httpx.Response:
        return self.request("POST", path, **kwargs)


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def bearer(signing_key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch):
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key()))
    jwk.update(kid="fixture", alg="RS256", use="sig")
    monkeypatch.setenv("AUTH_ISSUER", ISSUER)
    monkeypatch.setenv("AUTH_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("AUTH_JWKS_URL", f"{ISSUER}/jwks")
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: {"keys": [jwk]})

    def headers(subject: str = "student", **claims) -> dict[str, str]:
        token = jwt.encode(
            {
                "iss": ISSUER,
                "sub": subject,
                "aud": AUDIENCE,
                "exp": datetime.now(UTC) + timedelta(minutes=5),
                **claims,
            },
            signing_key,
            algorithm="RS256",
            headers={"kid": "fixture"},
        )
        return {"Authorization": f"Bearer {token}"}

    return headers


def vector(x: float, y: float = 0) -> list[float]:
    return [x, y, *([0.0] * 1534)]


@pytest.fixture
def add_job(db: sa.Engine):
    def add(number: int, **fields) -> UUID:
        internship_id = UUID(int=number)
        with db.begin() as conn:
            conn.execute(
                sa.insert(Internship).values(
                    **{
                        "id": internship_id,
                        "external_id": str(number),
                        "source": "test",
                        "title": "Software Engineering Intern",
                        "description": "Build Python services.",
                        "company": "Test Lab",
                        "location": "bengaluru",
                        "work_mode": "remote",
                        "skills_json": ["python"],
                        "stipend_min_inr": 20000,
                        "stipend_max_inr": 30000,
                        "apply_url": f"https://example.org/roles/{number}",
                        "content_hash": f"hash-{number}",
                        **fields,
                    }
                )
            )
        return internship_id

    return add
