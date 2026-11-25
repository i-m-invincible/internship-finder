"""Versioned, account-free corpus and embeddings for retrieval ablations."""

import hashlib
import json
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from app.db.models import Internship
from embedded_postgres import get_server
from sqlalchemy.engine import make_url

HERE = Path(__file__).resolve().parent
ROLES = json.loads((HERE / "catalogue.json").read_text())
DB = HERE.parent / "backend/app/db"


def stable_id(key):
    return uuid5(NAMESPACE_URL, "internship-finder-eval-v1/" + key)


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def embedding(text):
    """Sparse token counts plus a fixed occupational synonym dictionary."""
    words = tokens(text)
    vec = [0.0] * 1536
    for word in words:
        index = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big") % 1536
        vec[index] += 1
    for i, role in enumerate(ROLES):
        surfaces = [*role["titles"], *role["skills"]]
        if any(
            re.search(r"\b" + re.escape(term.lower()) + r"\b", text.lower())
            for term in surfaces
        ):
            vec[i] += 4
    if not any(vec):
        vec[-1] = 1
    return vec


@contextmanager
def database():
    with (
        TemporaryDirectory(prefix="finder-eval-") as tmp,
        get_server(Path(tmp) / "data", cleanup_mode="delete") as server,
    ):
        url = make_url(server.get_uri("postgres")).set(drivername="postgresql+psycopg")
        engine = sa.create_engine(url)
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql((DB / "0001_schema.sql").read_text())
                for role in ROLES:
                    for suffix, title, mode, city, pay in [
                        ("a", role["titles"][0], "remote", role["city"], 32000),
                        ("b", role["titles"][1], "onsite", role["city"], 18000),
                        ("c", role["titles"][2], "hybrid", "pune", 25000),
                        ("d", role["titles"][1], "remote", "delhi", 0),
                    ]:
                        key = f"{role['key']}-{suffix}"
                        conn.execute(
                            sa.insert(Internship).values(
                                id=stable_id(key),
                                source="eval",
                                external_id=key,
                                title=title + " intern",
                                company="Campus Lab " + suffix.upper(),
                                description=(
                                    "Summer placement in " + role["titles"][0]
                                    if suffix == "b"
                                    else "Summer engineering placement"
                                ),
                                skills_json=role["skills"],
                                location=city,
                                work_mode=mode,
                                stipend_min_inr=pay,
                                stipend_max_inr=pay,
                                content_hash=key,
                                apply_url=f"https://example.org/{key}",
                                # Some newly ingested jobs are searchable before vector backfill.
                                embedding=(
                                    None
                                    if suffix == "b"
                                    and role["key"] in {"api", "data", "ux", "test"}
                                    else embedding(" ".join([title, *role["skills"]]))
                                ),
                            )
                        )
            yield engine
        finally:
            engine.dispose()
