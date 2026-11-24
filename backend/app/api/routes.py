import logging
from time import perf_counter
from typing import Annotated, Literal

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query
from openai import APITimeoutError, OpenAIError
from pydantic import ValidationError

from app.agent import responses, store
from app.agent.orchestrator import chat
from app.api.auth import AuthenticatedUser, Engine
from app.api.schemas import ChatReply, ChatRequest, InteractionRequest, SearchQuery
from app.contracts import (
    ParseResumeProfile,
    ResumeProfile,
    SearchInternships,
    SearchResult,
    WriteAck,
)
from app.search import retrieve

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.post("/chat")
def chat_route(
    request: ChatRequest, user_id: AuthenticatedUser, engine: Engine
) -> ChatReply:
    started = perf_counter()
    try:
        result = chat(engine, user_id, request)
    except store.ConversationNotFound as exc:
        raise HTTPException(404, "Conversation was not found") from exc
    except store.ConversationBusy as exc:
        raise HTTPException(
            409, "A turn is already running", headers={"Retry-After": "1"}
        ) from exc
    logger.info(
        "Turn %s completed with %s in %.3fs",
        request.turn_id,
        result.outcome,
        perf_counter() - started,
    )
    return result


@router.post("/resume/parse")
def resume_route(
    request: ParseResumeProfile, user_id: AuthenticatedUser
) -> ResumeProfile:
    try:
        return responses.parse_resume(request)
    except APITimeoutError as exc:
        raise HTTPException(504, "Resume parsing timed out") from exc
    except (OpenAIError, responses.DraftUnavailable, ValidationError) as exc:
        raise HTTPException(502, "Resume parsing is unavailable") from exc


@router.get("/internships/search")
def search_route(
    query: Annotated[SearchQuery, Query()], user_id: AuthenticatedUser, engine: Engine
) -> SearchResult:
    with engine.connect() as conn:
        with conn.begin():
            saved = (
                store.preferences(conn, user_id) if query.use_saved_preferences else {}
            )
        text = query.query or " ".join(saved.get("target_roles", []))[:512].strip()
        if not text or "\x00" in text:
            raise HTTPException(422, "Provide a search query or save a target role")
        args = SearchInternships(
            query=text,
            min_stipend_inr=(
                query.min_stipend_inr
                if query.min_stipend_inr is not None
                else saved.get("min_stipend_inr")
            ),
            work_mode=query.work_mode or saved.get("work_mode"),
            locations=query.locations
            if query.locations is not None
            else saved.get("preferred_locations", []),
            skills=query.skills,
            limit=query.limit,
        )
        result = retrieve(conn, user_id, args)
        with conn.begin():
            store.record_search_exposure(
                conn, user_id, [listing.internship_id for listing in result.listings]
            )
        return result


@router.post("/interactions", status_code=201)
def interaction_route(
    request: InteractionRequest, user_id: AuthenticatedUser, engine: Engine
) -> WriteAck:
    with engine.begin() as conn:
        if not store.was_exposed(conn, user_id, request.internship_id):
            raise HTTPException(403, "Listing has not been shown to this user")
        store.add_interaction(conn, user_id, request.internship_id, request.event_type)
    return WriteAck(applied=True)


@router.get("/health")
def health_route(engine: Engine) -> dict[str, Literal["ok"]]:
    with engine.connect() as conn:
        ready = conn.scalar(
            sa.text("""
            SELECT to_regclass('internships') IS NOT NULL AND to_regclass('messages') IS NOT NULL
                AND to_regtype('vector') IS NOT NULL
        """)
        )
    if not ready:
        raise HTTPException(503, "Database schema is unavailable")
    return {"status": "ok"}
