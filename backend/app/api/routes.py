import logging
import os
from time import perf_counter
from typing import Annotated, Literal

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query, Request, Response
from openai import APITimeoutError, OpenAIError
from pydantic import ValidationError

from app.agent import responses, store
from app.agent.orchestrator import chat
from app.api.auth import (
    STUDENT_COOKIE,
    AuthenticatedUser,
    Engine,
    browser_key,
    browser_student,
    check_browser_origin,
    issue_browser_session,
    secure_browser_cookie,
)
from app.api.schemas import (
    BrowserSession,
    ChatReply,
    ChatRequest,
    InteractionRequest,
    PublicConfig,
    SearchQuery,
    StudentAuthConfig,
)
from app.contracts import (
    ParseResumeProfile,
    ResumeProfile,
    SearchInternships,
    SearchResult,
    WriteAck,
)
from app.search import retrieve, saved_cards

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.get("/config", response_model_exclude_defaults=True)
def public_config(request: Request, response: Response) -> PublicConfig:
    response.headers["Cache-Control"] = "no-store"
    signing_key = browser_key()
    if signing_key:
        return PublicConfig(
            auth=None,
            browser_sessions=True,
            student_id=browser_student(request, signing_key),
        )
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if (
        url.startswith("https://")
        and key.startswith("sb_publishable_")
        and all(
            os.getenv(name)
            for name in ("AUTH_ISSUER", "AUTH_AUDIENCE", "AUTH_JWKS_URL")
        )
    ):
        return PublicConfig(auth=StudentAuthConfig(url=url, publishable_key=key))
    return PublicConfig(auth=None)


@router.post("/browser-session")
def start_browser_session(request: Request, response: Response) -> BrowserSession:
    key = browser_key()
    if key is None:
        raise HTTPException(404, "Browser sign-in is unavailable")
    check_browser_origin(request)
    response.headers["Cache-Control"] = "no-store"
    return BrowserSession(student_id=issue_browser_session(request, response, key))


@router.delete("/browser-session", status_code=204)
def end_browser_session(request: Request) -> Response:
    check_browser_origin(request)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(
        STUDENT_COOKIE,
        secure=secure_browser_cookie(request),
        httponly=True,
        samesite="strict",
    )
    return response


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


@router.get("/internships/saved")
def shortlist_route(
    user_id: AuthenticatedUser, engine: Engine, response: Response
) -> SearchResult:
    response.headers["Cache-Control"] = "no-store"
    with engine.connect() as conn:
        return saved_cards(conn, user_id)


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
