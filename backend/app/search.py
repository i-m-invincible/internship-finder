import json
import logging
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from openai import OpenAIError

from app.contracts import Listing, SearchInternships, SearchResult
from app.db.models import Internship as Job, UserInteraction
from app.embeddings import checked, embed
from app.normalize import keys

RRF = sa.text(
    (Path(__file__).parent / "db/hybrid_search.sql").read_text(encoding="utf8")
)


def query_vector(query: str) -> list[float] | None:
    try:
        return embed([query])[0]
    except (OpenAIError, ValueError):
        logging.getLogger(__name__).info(
            "Query embedding unavailable, using lexical ranking"
        )
        return None


def search(
    conn: sa.Connection,
    user_id: UUID,
    args: SearchInternships,
    vector: list[float] | None,
) -> SearchResult:
    params = args.model_dump()
    params.update(
        locations=keys(args.locations),
        skills=keys(args.skills),
        user_id=user_id,
        query_embedding=json.dumps(checked(vector)) if vector is not None else None,
    )
    conn.execute(sa.text("SET LOCAL hnsw.iterative_scan = strict_order"))
    rows = conn.execute(RRF, params).mappings()
    return SearchResult(listings=[Listing.model_validate(row) for row in rows])


def current_cards(
    conn: sa.Connection, user_id: UUID, evidence: dict[UUID, Listing]
) -> dict[UUID, Listing]:
    dismissed = sa.select(UserInteraction.internship_id).where(
        UserInteraction.user_id == user_id, UserInteraction.event_type == "dismiss"
    )
    columns = [
        getattr(Job, k)
        for k in Listing.model_fields
        if k not in {"internship_id", "score"}
    ]
    rows = conn.execute(
        sa.select(Job.id.label("internship_id"), *columns).where(
            Job.id.in_(evidence.keys()),
            Job.is_active,
            Job.id.not_in(dismissed),
            sa.or_(
                Job.expires_at.is_(None), Job.expires_at > sa.func.statement_timestamp()
            ),
        )
    ).mappings()
    return {
        row["internship_id"]: Listing.model_validate(
            {**row, "score": evidence[row["internship_id"]].score}
        )
        for row in rows
    }
