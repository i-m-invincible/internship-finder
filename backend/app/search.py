import json
import logging
from pathlib import Path
from time import perf_counter
from uuid import UUID

import sqlalchemy as sa
from openai import OpenAIError

from app.agent.store import RetrievalMode
from app.contracts import Listing, SearchInternships, SearchResult
from app.db.models import Internship as Job
from app.db.models import UserInteraction
from app.embeddings import checked, embed
from app.normalize import keys
from app.runtime import free_launch

RRF = sa.text(
    (Path(__file__).parent / "db/hybrid_search.sql").read_text(encoding="utf8")
)
logger = logging.getLogger(__name__)
CARD_COLUMNS = tuple(
    getattr(Job, field)
    for field in Listing.model_fields
    if field not in {"internship_id", "score"}
)


def query_vector(query: str) -> list[float] | None:
    if free_launch():
        return None
    try:
        return embed([query])[0]
    except (OpenAIError, ValueError):
        logger.info("Query embedding unavailable, using lexical ranking")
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
    conn.execute(sa.text("SET LOCAL statement_timeout = '3s'"))
    conn.execute(sa.text("SET LOCAL hnsw.iterative_scan = strict_order"))
    rows = conn.execute(RRF, params).mappings()
    return SearchResult(listings=[Listing.model_validate(dict(row)) for row in rows])


def retrieve(
    conn: sa.Connection, user_id: UUID, args: SearchInternships
) -> SearchResult:
    result, _ = retrieve_with_mode(conn, user_id, args)
    return result


def retrieve_with_mode(
    conn: sa.Connection, user_id: UUID, args: SearchInternships
) -> tuple[SearchResult, RetrievalMode]:
    started = perf_counter()
    vector = query_vector(args.query)
    try:
        with conn.begin():
            result = search(conn, user_id, args, vector)
    except sa.exc.OperationalError as exc:
        # A disconnected session may have owned a conversation advisory lock.
        if exc.connection_invalidated:
            raise
        logger.info("Retrying catalogue search after a transient database error")
        with conn.begin():
            result = search(conn, user_id, args, vector)
    logger.info(
        "Catalogue search took %.3fs; %d results",
        perf_counter() - started,
        len(result.listings),
    )
    return result, "hybrid" if vector is not None else "lexical"


def visible_cards(user_id: UUID) -> sa.Select:
    dismissed = sa.select(UserInteraction.internship_id).where(
        UserInteraction.user_id == user_id, UserInteraction.event_type == "dismiss"
    )
    return sa.select(Job.id.label("internship_id"), *CARD_COLUMNS).where(
        Job.is_active,
        Job.id.not_in(dismissed),
        sa.or_(
            Job.expires_at.is_(None), Job.expires_at > sa.func.statement_timestamp()
        ),
    )


def current_cards(
    conn: sa.Connection, user_id: UUID, evidence: dict[UUID, Listing]
) -> dict[UUID, Listing]:
    if not evidence:
        return {}
    rows = conn.execute(visible_cards(user_id).where(Job.id.in_(evidence))).mappings()
    return {
        row["internship_id"]: Listing.model_validate(
            {**row, "score": evidence[row["internship_id"]].score}
        )
        for row in rows
    }


def saved_cards(conn: sa.Connection, user_id: UUID) -> SearchResult:
    saves = (
        sa.select(
            UserInteraction.internship_id,
            sa.func.max(UserInteraction.created_at).label("saved_at"),
        )
        .where(UserInteraction.user_id == user_id, UserInteraction.event_type == "save")
        .group_by(UserInteraction.internship_id)
        .subquery()
    )
    rows = conn.execute(
        visible_cards(user_id)
        .join(saves, Job.id == saves.c.internship_id)
        .order_by(saves.c.saved_at.desc(), Job.id)
        .limit(20)
    ).mappings()
    listings = [Listing.model_validate({**row, "score": 0.0}) for row in rows]
    return SearchResult(listings=listings)
