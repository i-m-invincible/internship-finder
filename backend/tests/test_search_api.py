from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from conftest import FIND_URL, vector

from app import search
from app.db.models import User, UserInteraction, UserPreference


def listing_ids(response):
    assert response.status_code == 200, response.text
    return [listing["internship_id"] for listing in response.json()["listings"]]


def test_health_auth_and_search_validation(api, bearer):
    assert api.get("/api/health").json() == {"status": "ok"}
    assert api.get(FIND_URL, params={"query": "Python"}).status_code == 401
    assert (
        api.get(
            FIND_URL, params={"query": "Python"}, headers=bearer(aud="wrong")
        ).status_code
        == 401
    )
    assert (
        api.get(
            FIND_URL,
            params={"query": "Python"},
            headers=bearer(iss="https://wrong.example.org"),
        ).status_code
        == 401
    )
    assert (
        api.get(
            FIND_URL, params={"query": "Python", "limit": 21}, headers=bearer()
        ).status_code
        == 422
    )
    assert api.get(FIND_URL, headers=bearer()).status_code == 422


def test_public_config_exposes_only_supabase_publishable_configuration(
    api, bearer, monkeypatch
):
    bearer()
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/")
    monkeypatch.setenv(
        "SUPABASE_PUBLISHABLE_KEY", "sb_secret_should_not_leave_the_server"
    )
    assert api.get("/api/config").json() == {"auth": None}

    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_fixture")
    config = api.get("/api/config")
    assert config.headers["cache-control"] == "no-store"
    assert config.json() == {
        "auth": {
            "url": "https://example.supabase.co",
            "publishable_key": "sb_publishable_fixture",
        }
    }


def test_shortlist_is_per_student_and_excludes_dismissals(api, bearer, add_job):
    job = add_job(1)
    headers = bearer()
    assert listing_ids(
        api.get(FIND_URL, params={"query": "Python"}, headers=headers)
    ) == [str(job)]
    action = {"internship_id": str(job), "event_type": "save"}
    for _ in range(2):
        assert (
            api.post("/api/interactions", headers=headers, json=action).status_code
            == 201
        )
    assert listing_ids(api.get("/api/internships/saved", headers=headers)) == [str(job)]
    assert (
        listing_ids(
            api.get("/api/internships/saved", headers=bearer("another student"))
        )
        == []
    )
    assert (
        api.post(
            "/api/interactions",
            headers=headers,
            json=action | {"event_type": "dismiss"},
        ).status_code
        == 201
    )
    assert listing_ids(api.get("/api/internships/saved", headers=headers)) == []


def test_rrf_filters_and_personal_boosts_in_pgvector(
    api, bearer, db, add_job, monkeypatch
):
    monkeypatch.setattr(search, "query_vector", lambda _: vector(1))
    dual = add_job(
        1,
        title="Python Intern",
        skills_json=["python", "sql", "react", "rust"],
        embedding=vector(1),
    )
    lexical = add_job(2, skills_json=[])
    semantic = add_job(
        3,
        description="Build compiler tools.",
        skills_json=[],
        embedding=vector(0.8, 0.6),
    )
    tied_lexical = add_job(4, skills_json=[])
    dismissed = add_job(5, title="Python Intern", embedding=vector(1))
    add_job(6, expires_at=datetime.now(UTC) - timedelta(seconds=1), embedding=vector(1))
    add_job(7, is_active=False, embedding=vector(1))
    add_job(8, stipend_min_inr=None, stipend_max_inr=None, embedding=vector(1))
    add_job(9, location="pune", embedding=vector(1))
    add_job(10, work_mode="hybrid", embedding=vector(1))
    add_job(11, stipend_min_inr=10000, embedding=vector(1))

    headers = bearer()
    params = {
        "query": "Python",
        "work_mode": "remote",
        "locations": "Bangalore",
        "min_stipend_inr": "15000",
    }
    assert str(dismissed) in listing_ids(
        api.get(FIND_URL, params=params, headers=headers)
    )
    for _ in range(4):
        assert (
            api.post(
                "/api/interactions",
                headers=headers,
                json={
                    "internship_id": str(dual),
                    "event_type": "click",
                },
            ).status_code
            == 201
        )
    assert (
        api.post(
            "/api/interactions",
            headers=headers,
            json={
                "internship_id": str(dismissed),
                "event_type": "dismiss",
            },
        ).status_code
        == 201
    )

    with db.begin() as conn:
        user_id = conn.execute(sa.select(User.id)).scalar_one()
        conn.execute(
            sa.insert(UserPreference).values(
                user_id=user_id, skills=["python", "sql", "react", "rust", "sql"]
            )
        )
        assert conn.scalar(sa.select(sa.func.count()).select_from(UserInteraction)) == 5

    result = api.get(FIND_URL, params=params, headers=headers)
    assert listing_ids(result) == [
        str(dual),
        str(lexical),
        str(semantic),
        str(tied_lexical),
    ]
    assert [item["score"] for item in result.json()["listings"]] == pytest.approx(
        [
            2 / 61 + 0.005,
            1 / 62,
            1 / 62,
            1 / 63,
        ]
    )
    assert (
        listing_ids(
            api.get(FIND_URL, params=params | {"skills": "JS"}, headers=headers)
        )
        == []
    )
    assert listing_ids(
        api.get(FIND_URL, params=params | {"skills": ["SQL", "Go"]}, headers=headers)
    ) == [str(dual)]

    second_user = api.get(FIND_URL, params=params, headers=bearer("another student"))
    assert str(dismissed) in listing_ids(second_user)
    assert all(item["score"] <= 2 / 61 for item in second_user.json()["listings"])


def test_migration_installs_generated_column_and_index_operator_classes(db):
    with db.connect() as conn:
        version = conn.scalar(sa.text("SHOW server_version_num"))
        extension = conn.scalar(
            sa.text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        generated = conn.scalar(
            sa.text("""
            SELECT attgenerated FROM pg_attribute
            WHERE attrelid = 'internships'::regclass AND attname = 'search_tsv'
        """)
        )
        indexes = dict(
            conn.execute(
                sa.text("""
            SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'internships'
        """)
            )
            .tuples()
            .all()
        )
    assert int(version) >= 170000
    assert tuple(map(int, extension.split(".")[:2])) >= (0, 8)
    assert generated == "s"
    assert (
        "USING hnsw (embedding vector_cosine_ops)" in indexes["ix_internships_cosine"]
    )
    assert "USING gin (search_tsv)" in indexes["ix_internships_search"]
