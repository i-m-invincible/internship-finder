import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID, uuid4, uuid5

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, insert

from app.contracts import Contract, Event
from app.db.models import Conversation, Message, User, UserInteraction, UserPreference

FailureCode = Literal["invalid_arguments", "forbidden", "unavailable", "timeout"]
ReceiptStatus = Literal["pending", "ok"] | FailureCode


class ToolReceipt(Contract):
    call_id: str
    name: str
    arguments: dict[str, Any]
    status: ReceiptStatus
    output: dict[str, Any] | None


@dataclass(frozen=True)
class Entry:
    id: UUID
    turn_id: UUID
    role: str
    content: str
    receipts: list[ToolReceipt]


class ConversationBusy(Exception):
    pass


class ConversationNotFound(Exception):
    pass


@contextmanager
def conversation_lock(
    engine: sa.Engine, conversation_id: UUID
) -> Iterator[sa.Connection]:
    key = int.from_bytes(
        hashlib.sha256(b"internship-chat:" + conversation_id.bytes).digest()[:8],
        byteorder="big",
        signed=True,
    )
    with engine.connect() as conn:
        with conn.begin():
            acquired = conn.scalar(sa.select(sa.func.pg_try_advisory_lock(key)))
        if not acquired:
            raise ConversationBusy
        try:
            yield conn
        finally:
            # An invalidated connection has already lost its session and lock.
            if not conn.invalidated:
                try:
                    with conn.begin():
                        conn.scalar(sa.select(sa.func.pg_advisory_unlock(key)))
                except sa.exc.SQLAlchemyError:
                    conn.invalidate()


def user_for_subject(conn: sa.Connection, issuer: str, subject: str) -> UUID:
    qualified = json.dumps([issuer, subject], separators=(",", ":"))
    statement = insert(User).values(auth_subject=qualified)
    user_id = conn.scalar(statement.on_conflict_do_nothing().returning(User.id))
    if user_id is not None:
        return user_id
    return conn.execute(
        sa.select(User.id).where(User.auth_subject == qualified)
    ).scalar_one()


def own_conversation(
    conn: sa.Connection,
    conversation_id: UUID,
    user_id: UUID,
    *,
    create: bool = False,
) -> None:
    if create:
        conn.execute(
            insert(Conversation)
            .values(
                id=conversation_id,
                user_id=user_id,
            )
            .on_conflict_do_nothing()
        )
    owner = conn.scalar(
        sa.select(Conversation.user_id).where(Conversation.id == conversation_id)
    )
    if owner != user_id:
        raise ConversationNotFound


def history(conn: sa.Connection, conversation_id: UUID) -> list[Entry]:
    rows = conn.execute(
        sa.select(
            Message.id,
            Message.turn_id,
            Message.role,
            Message.content,
            Message.tool_calls_json,
        )
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.sequence)
    )
    return [
        Entry(
            row.id,
            row.turn_id,
            row.role,
            row.content,
            [ToolReceipt.model_validate(receipt) for receipt in row.tool_calls_json],
        )
        for row in rows
    ]


def append_message(
    conn: sa.Connection,
    conversation_id: UUID,
    turn_id: UUID,
    role: Literal["user", "tool", "assistant"],
    content: str,
    receipts: list[ToolReceipt] | None = None,
) -> UUID:
    sequence = (
        sa.select(sa.func.coalesce(sa.func.max(Message.sequence), 0) + 1)
        .where(
            Message.conversation_id == conversation_id,
        )
        .scalar_subquery()
    )
    return conn.execute(
        sa.insert(Message)
        .values(
            conversation_id=conversation_id,
            turn_id=turn_id,
            sequence=sequence,
            role=role,
            content=content,
            tool_calls_json=[
                receipt.model_dump(mode="json") for receipt in receipts or []
            ],
        )
        .returning(Message.id)
    ).scalar_one()


def finish_receipt(conn: sa.Connection, entry_id: UUID, receipt: ToolReceipt) -> None:
    conn.execute(
        sa.update(Message)
        .where(Message.id == entry_id)
        .values(
            tool_calls_json=[receipt.model_dump(mode="json")],
        )
    )


def preferences(conn: sa.Connection, user_id: UUID) -> dict[str, Any]:
    rows = conn.execute(
        sa.select(
            UserPreference.skills,
            UserPreference.target_roles,
            UserPreference.min_stipend_inr,
            UserPreference.preferred_locations,
            UserPreference.work_mode,
            UserPreference.resume_summary,
        ).where(UserPreference.user_id == user_id)
    ).mappings()
    row = rows.one_or_none()
    return dict(row) if row is not None else {}


def save_preferences(conn: sa.Connection, user_id: UUID, patch: dict[str, Any]) -> None:
    statement = insert(UserPreference).values(user_id=user_id, **patch)
    conn.execute(
        statement.on_conflict_do_update(
            index_elements=[UserPreference.user_id],
            set_={field: statement.excluded[field] for field in patch},
        )
    )


def direct_search_id(user_id: UUID) -> UUID:
    return uuid5(user_id, "internship-direct-search")


def record_search_exposure(
    conn: sa.Connection, user_id: UUID, internship_ids: list[UUID]
) -> None:
    if not internship_ids:
        return
    conversation_id = direct_search_id(user_id)
    own_conversation(conn, conversation_id, user_id, create=True)
    # Serialize writes to this search history inside the short search transaction.
    conn.execute(
        sa.select(Conversation.id)
        .where(Conversation.id == conversation_id)
        .with_for_update()
    )
    append_message(
        conn,
        conversation_id,
        uuid4(),
        "assistant",
        json.dumps(
            {
                "internship_ids": [
                    str(internship_id) for internship_id in internship_ids
                ],
            }
        ),
    )


def was_exposed(conn: sa.Connection, user_id: UUID, internship_id: UUID) -> bool:
    # Older assistant messages may contain unstructured text.
    content = sa.type_coerce(
        sa.case(
            (
                sa.func.pg_input_is_valid(Message.content, "jsonb"),
                sa.cast(Message.content, JSONB),
            )
        ),
        JSONB,
    )
    exposure = (
        sa.select(Message.id)
        .join(Conversation)
        .where(
            Conversation.user_id == user_id,
            Message.role == "assistant",
            content.contains({"internship_ids": [str(internship_id)]}),
        )
    )
    return bool(conn.scalar(sa.select(exposure.exists())))


def add_interaction(
    conn: sa.Connection,
    user_id: UUID,
    internship_id: UUID,
    event: Event,
) -> None:
    conn.execute(
        sa.insert(UserInteraction).values(
            user_id=user_id,
            internship_id=internship_id,
            event_type=event,
        )
    )
