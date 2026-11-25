import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import sqlalchemy as sa


@lru_cache
def database() -> sa.Engine:
    return sa.create_engine(
        os.environ["DATABASE_URL"],
        pool_pre_ping=True,
        pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "10")),
        pool_timeout=float(os.getenv("DB_POOL_TIMEOUT", "5")),
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )


@contextmanager
def advisory_session(engine: sa.Engine, scope: bytes) -> Iterator[sa.Connection | None]:
    key = int.from_bytes(
        hashlib.sha256(scope).digest()[:8], byteorder="big", signed=True
    )
    with engine.connect() as conn:
        acquired = False
        try:
            with conn.begin():
                acquired = bool(
                    conn.scalar(sa.select(sa.func.pg_try_advisory_lock(key)))
                )
            yield conn if acquired else None
        finally:
            # An invalidated connection has already lost its session and lock.
            if acquired and not conn.invalidated:
                try:
                    with conn.begin():
                        conn.scalar(sa.select(sa.func.pg_advisory_unlock(key)))
                except sa.exc.SQLAlchemyError:
                    conn.invalidate()
