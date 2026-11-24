import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import sqlalchemy as sa
from conftest import vector

from app.db.models import Internship
from app.db.session import advisory_session
from app.normalize import stipend
from app.worker import ingest, sources

RAW = {
    "external_id": "same",
    "title": "Software Engineering Intern",
    "company": "Example",
    "location": "Bangalore, India",
    "skills": ["JS", "python", "Python"],
    "work_mode": "On-site",
    "stipend": "INR 20,000–30,000/month",
    "apply_url": "https://example.org/intern",
    "description": "Build  Python tools.",
}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("₹ 15k–20k/month", (15000, 20000)),
        ("INR 2.4 lakh per annum", (20000, 20000)),
        ("Rs. 3,00,000/year", (25000, 25000)),
        ("₹15–20k/month", (15000, 20000)),
        ("Unpaid", (0, 0)),
        ("Not disclosed", (None, None)),
        ("$2,000/month", (None, None)),
        ("INR 25,000", (None, None)),
        ("INR ,/month", (None, None)),
        ("INR 30k–20k/month", (None, None)),
    ],
)
def test_stipend_parsing(raw, expected):
    assert stipend(raw) == expected


def test_content_hash_deduplicates_equivalent_normalized_records():
    base = ingest.normalized("test", RAW)
    same = ingest.normalized(
        "test",
        RAW
        | {
            "location": "Bengaluru",
            "work_mode": "onsite",
            "description": "Build Python tools.",
            "skills": ["javascript", "PYTHON"],
            "stipend": "INR 20k - 30k/month",
        },
    )
    changed = ingest.normalized("test", RAW | {"description": "Build Python APIs."})
    assert base == same
    assert base["skills_json"] == ["javascript", "python"]
    assert base["location"] == "bengaluru"
    assert base["content_hash"] != changed["content_hash"]


def test_worker_batches_embeddings_and_preserves_unchanged_rows(db):
    batches = []

    def encoder(inputs):
        batches.append(inputs)
        return [vector(1.0) for _ in inputs]

    records = [RAW | {"external_id": str(n)} for n in range(33)]
    ingest.refresh(db, "fixture", [*records, records[0]], encoder)
    assert [len(batch) for batch in batches] == [32, 1]
    with db.connect() as conn:
        original = conn.execute(
            sa.select(Internship.id, Internship.updated_at).where(
                Internship.external_id == "0",
            )
        ).one()

    ingest.refresh(db, "fixture", records, encoder)
    with db.connect() as conn:
        unchanged = conn.execute(
            sa.select(Internship.id, Internship.updated_at).where(
                Internship.external_id == "0",
            )
        ).one()
    assert original == unchanged
    assert len(batches) == 2

    ingest.refresh(db, "fixture", [records[0] | {"stipend": "INR 32k/month"}], encoder)
    assert len(batches) == 2
    ingest.refresh(
        db,
        "fixture",
        [records[0] | {"description": "Build improved Python tools."}],
        encoder,
    )
    assert [len(batch) for batch in batches] == [32, 1, 1]
    with db.connect() as conn:
        active = (
            conn.execute(sa.select(Internship.id).where(Internship.is_active))
            .scalars()
            .all()
        )
        assert active == [original.id]

    with db.begin() as conn:
        conn.execute(
            sa.update(Internship)
            .where(Internship.id == original.id)
            .values(
                expires_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
    subprocess.run(
        [sys.executable, "-m", "app.worker.ingest", "--offline"],
        env=os.environ | {"DATABASE_URL": db.url.render_as_string(hide_password=False)},
        check=True,
        timeout=15,
    )
    with db.connect() as conn:
        assert (
            conn.scalar(
                sa.select(Internship.is_active).where(Internship.id == original.id)
            )
            is False
        )
        seeds = (
            conn.execute(
                sa.select(Internship.external_id).where(Internship.source == "seed")
            )
            .scalars()
            .all()
        )
    assert set(seeds) == {
        record["external_id"]
        for record in json.loads(ingest.SEED.read_text(encoding="utf-8"))
    }


def test_worker_fetches_public_feed_shapes_and_normalizes_inr_stipend():
    def feed(request):
        if request.url.host == "boards-api.greenhouse.io":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 12,
                            "title": "Backend Intern",
                            "location": {"name": "Bangalore, India"},
                            "absolute_url": "https://example.org/greenhouse",
                            "content": "&lt;p&gt;Python&lt;/p&gt;",
                        }
                    ]
                },
            )
        assert request.url.host == "api.lever.co"
        assert request.url.params["skip"] == "0"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "lever-1",
                    "text": "AI Intern",
                    "categories": {"location": "Pune"},
                    "applyUrl": "https://example.org/lever",
                    "workplaceType": "on-site",
                    "descriptionPlain": "PyTorch",
                    "salaryRange": {
                        "currency": "INR",
                        "interval": "per-year-salary",
                        "min": 240000,
                        "max": 360000,
                    },
                }
            ],
        )

    with httpx.Client(transport=httpx.MockTransport(feed)) as client:
        greenhouse = next(sources.fetch(sources.GREENHOUSE, client))
        lever = next(sources.fetch(sources.LEVER, client))
    gh = ingest.normalized(sources.GREENHOUSE, greenhouse)
    lv = ingest.normalized(sources.LEVER, lever)
    assert gh["location"] == "bengaluru"
    assert gh["skills_json"] == ["python"]
    assert lv["work_mode"] == "onsite"
    assert lv["stipend_min_inr"] == 20000
    assert lv["stipend_max_inr"] == 30000


def test_overlapping_worker_skips_an_in_progress_snapshot(db):
    ingest.refresh(db, "fixture", [RAW], None)
    with advisory_session(db, b"internship-ingest:fixture") as conn:
        assert conn is not None
        ingest.refresh(db, "fixture", [], None)
    with db.connect() as conn:
        assert conn.scalar(sa.select(Internship.is_active)) is True
