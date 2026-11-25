import logging
import os
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query, Request, Response
from openai import APITimeoutError, OpenAIError
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert

from app.agent import responses, store
from app.agent.orchestrator import chat
from app.api.auth import (
    BROWSER_ISSUER,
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
    ClearFilters,
    InteractionRequest,
    OperatorProfile,
    PublicConfig,
    SearchQuery,
    StudentAuthConfig,
    ToolTrace,
    TurnTelemetry,
)
from app.contracts import (
    ParseResumeProfile,
    ResumeProfile,
    SearchInternships,
    SearchResult,
    WriteAck,
)
from app.db.models import (
    Conversation,
    Internship,
    Message,
    UserInteraction,
    UserPreference,
)
from app.search import retrieve, saved_cards, visible_cards

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.get("/config", response_model_exclude_defaults=True)
def public_config(request: Request) -> PublicConfig:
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
def start_browser_session(
    request: Request, response: Response, engine: Engine
) -> BrowserSession:
    key = browser_key()
    if key is None:
        raise HTTPException(404, "Browser sign-in is unavailable")
    check_browser_origin(request)
    subject = issue_browser_session(request, response, key)
    with engine.begin() as conn:
        user_id = store.user_for_subject(conn, BROWSER_ISSUER, str(subject))
        conn.execute(
            insert(UserPreference)
            .values(
                user_id=user_id,
                skills=["python", "fastapi", "postgresql"],
                target_roles=["backend"],
            )
            .on_conflict_do_nothing(index_elements=[UserPreference.user_id])
        )
    return BrowserSession(student_id=subject)


@router.get("/operator")
def operator_route(user_id: AuthenticatedUser, engine: Engine) -> OperatorProfile:
    with engine.begin() as conn:
        prefs = store.preferences(conn, user_id)
        saved = sa.select(UserInteraction.internship_id).where(
            UserInteraction.user_id == user_id, UserInteraction.event_type == "save"
        )
        shortlist = visible_cards(user_id).where(Internship.id.in_(saved)).subquery()
        saved_count = conn.scalar(sa.select(sa.func.count()).select_from(shortlist))
        dismissed_count = conn.scalar(
            sa.select(sa.func.count(sa.distinct(UserInteraction.internship_id))).where(
                UserInteraction.user_id == user_id,
                UserInteraction.event_type == "dismiss",
            )
        )
    return OperatorProfile(
        skills=prefs.get("skills", []),
        target_roles=prefs.get("target_roles", []),
        work_mode=prefs.get("work_mode"),
        min_stipend_inr=prefs.get("min_stipend_inr"),
        saved_count=saved_count or 0,
        dismissed_count=dismissed_count or 0,
    )


@router.post("/operator/clear")
def clear_operator_filters(
    request: ClearFilters, user_id: AuthenticatedUser, engine: Engine
) -> WriteAck:
    with engine.begin() as conn:
        store.save_preferences(conn, user_id, dict.fromkeys(request.fields))
    return WriteAck(applied=True)


@router.get("/turns/{turn_id}/telemetry")
def turn_telemetry(
    turn_id: UUID,
    user_id: AuthenticatedUser,
    engine: Engine,
    conversation_id: UUID | None = None,
) -> TurnTelemetry:
    query = (
        sa.select(
            Message.conversation_id,
            Message.role,
            Message.tool_calls_json,
            Message.content,
        )
        .join(Conversation)
        .where(
            Conversation.user_id == user_id,
            Message.turn_id == turn_id,
            Conversation.id != store.direct_search_id(user_id),
            Message.role.in_(["tool", "assistant"]),
        )
        .order_by(Message.sequence)
    )
    if conversation_id is not None:
        query = query.where(Message.conversation_id == conversation_id)
    with engine.connect() as conn:
        rows = conn.execute(query).all()
    if len({row.conversation_id for row in rows}) > 1:
        raise HTTPException(409, "Specify the conversation ID for this turn")
    trace = TurnTelemetry()
    for row in rows:
        if row.role == "assistant":
            final = ChatReply.model_validate_json(row.content)
            trace.complete = True
            trace.verified_ids = final.internship_ids
            continue
        for raw in row.tool_calls_json:
            receipt = store.ToolReceipt.model_validate(raw)
            search = receipt.name == "search_internships"
            filters = (
                SearchInternships.model_validate(receipt.arguments)
                if search and receipt.arguments
                else None
            )
            trace.calls.append(
                ToolTrace(
                    call_id=receipt.call_id,
                    name=receipt.name,
                    status=receipt.status,
                    filters=filters,
                    retrieval_mode=receipt.retrieval_mode,
                    elapsed_ms=receipt.elapsed_ms,
                    result_count=(
                        len(receipt.output["listings"])
                        if search and receipt.status == "ok" and receipt.output
                        else None
                    ),
                )
            )
    return trace


@router.delete("/browser-session", status_code=204)
def end_browser_session(request: Request) -> Response:
    check_browser_origin(request)
    response = Response(status_code=204)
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
def shortlist_route(user_id: AuthenticatedUser, engine: Engine) -> SearchResult:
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
