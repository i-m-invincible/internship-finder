import argparse
import hashlib
import json
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

import httpx
import sqlalchemy as sa
from apscheduler.schedulers.blocking import BlockingScheduler
from pydantic import AwareDatetime, HttpUrl, TypeAdapter
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Internship as Job
from app.db.session import advisory_session, database
from app.embeddings import checked, embed
from app.normalize import key, keys, stipend
from app.runtime import free_launch
from app.worker.sources import (
    GREENHOUSE,
    LEVER,
    extract_skills,
    fetch,
    technical_intern,
)

BatchEmbed = Callable[[list[str]], list[list[float]]]
SEED = Path(__file__).with_name("seed.json")
TIMESTAMP = TypeAdapter(AwareDatetime)
logger = logging.getLogger(__name__)


def normalized(source: str, raw: dict) -> dict:
    title = raw["title"].strip()
    description = " ".join(raw["description"].split())
    location = (raw.get("location") or "").split(",")[0].strip()
    mode = key(raw.get("work_mode") or location)
    low, high = stipend(raw.get("stipend") or "")
    row = {
        "source": source,
        "external_id": raw["external_id"],
        "title": title,
        "company": raw["company"].strip(),
        "description": description,
        "location": key(location) or None,
        "work_mode": mode if mode in {"remote", "onsite", "hybrid"} else None,
        "skills_json": keys(
            raw.get("skills", []) + extract_skills(title + " " + description)
        ),
        "stipend_min_inr": low,
        "stipend_max_inr": high,
        "apply_url": str(HttpUrl(raw["apply_url"])),
        "duration_months": raw.get("duration_months"),
    }
    for field in ("posted_at", "expires_at"):
        value = raw.get(field)
        row[field] = TIMESTAMP.validate_python(value).astimezone(UTC) if value else None
    canonical = json.dumps(
        row, sort_keys=True, separators=(",", ":"), default=str
    ).encode()
    row["content_hash"] = hashlib.sha256(canonical).hexdigest()
    return row


def refresh(
    engine: sa.Engine, source: str, records: Iterable[dict], encoder: BatchEmbed | None
) -> None:
    # Scheduled jobs and manual refreshes share a snapshot lock for each source.
    with advisory_session(engine, b"internship-ingest:" + source.encode()) as conn:
        if conn is None:
            logger.info("Source refresh is already running for %s", source)
            return
        _refresh_locked(conn, source, records, encoder)


def _refresh_locked(
    conn: sa.Connection,
    source: str,
    records: Iterable[dict],
    encoder: BatchEmbed | None,
) -> None:
    rows = {}
    for raw in records:
        if technical_intern(raw["title"]):
            row = normalized(source, raw)
            rows[row["external_id"]] = row
    pending = []
    with conn.begin():
        for row in rows.values():
            active = row["expires_at"] is None or row["expires_at"] > datetime.now(UTC)
            stmt = insert(Job).values(**row, is_active=active)
            changed = {k: getattr(stmt.excluded, k) for k in row}
            input_changed = sa.or_(
                *(
                    getattr(Job, k) != changed[k]
                    for k in ("title", "description", "skills_json")
                )
            )
            conn.execute(
                stmt.on_conflict_do_update(
                    index_elements=["source", "external_id"],
                    set_={
                        **changed,
                        "is_active": active,
                        "updated_at": sa.func.now(),
                        "embedding": sa.case(
                            (input_changed, None), else_=Job.embedding
                        ),
                    },
                    where=sa.or_(
                        Job.content_hash != row["content_hash"], Job.is_active != active
                    ),
                )
            )
        conn.execute(
            sa.update(Job)
            .where(
                Job.source == source, Job.is_active, Job.external_id.not_in(list(rows))
            )
            .values(is_active=False, updated_at=sa.func.now())
        )
        if encoder:
            pending = list(
                conn.execute(
                    sa.select(
                        Job.id,
                        Job.content_hash,
                        Job.title,
                        Job.skills_json,
                        Job.description,
                    ).where(
                        Job.source == source, Job.is_active, Job.embedding.is_(None)
                    )
                )
            )
    if encoder:
        for batch in batched(pending, 32):
            vectors = encoder(
                [
                    "\n".join([r.title, ", ".join(r.skills_json), r.description])
                    for r in batch
                ]
            )
            with conn.begin():
                for record, vector in zip(batch, vectors, strict=True):
                    conn.execute(
                        sa.update(Job)
                        .where(
                            Job.id == record.id,
                            Job.content_hash == record.content_hash,
                            Job.is_active,
                            Job.embedding.is_(None),
                        )
                        .values(embedding=checked(vector))
                    )


def run(offline: bool = False) -> None:
    engine = database()
    with engine.begin() as conn:
        conn.execute(
            sa.update(Job)
            .where(Job.is_active, Job.expires_at <= sa.func.now())
            .values(is_active=False, updated_at=sa.func.now())
        )
    if offline:
        refresh(engine, "seed", json.loads(SEED.read_text(encoding="utf-8")), None)
        return
    failed = []
    encoder = None if free_launch() else embed
    with httpx.Client(timeout=20, transport=httpx.HTTPTransport(retries=1)) as http:
        for source in (GREENHOUSE, LEVER):
            try:
                refresh(engine, source, fetch(source, http), encoder)
            except Exception:
                logger.exception("Source refresh failed for %s", source)
                failed.append(source)
    if failed:
        raise RuntimeError(f"Refresh failed for {failed}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--offline", action="store_true", help="load lexical-only local seed"
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="refresh immediately and every six hours",
    )
    args = parser.parse_args()
    if args.schedule:
        scheduler = BlockingScheduler(timezone="UTC")
        scheduler.add_job(
            run,
            "interval",
            hours=6,
            args=[args.offline],
            next_run_time=datetime.now(UTC),
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
    else:
        run(args.offline)


if __name__ == "__main__":
    main()
