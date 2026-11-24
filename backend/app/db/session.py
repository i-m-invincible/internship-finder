import os
from functools import lru_cache

from sqlalchemy import Engine, create_engine


@lru_cache
def database() -> Engine:
    return create_engine(
        os.environ["DATABASE_URL"],
        pool_pre_ping=True,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )
