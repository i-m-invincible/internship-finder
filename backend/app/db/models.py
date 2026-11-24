"""PostgreSQL 17 mappings. Monetary values are monthly INR."""
from datetime import datetime
from typing import ClassVar
from uuid import UUID

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {datetime: sa.DateTime(timezone=True), str: sa.Text}


def primary_id():
    return mapped_column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))


def created_time():
    return mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())


def owner_id(table):
    return sa.ForeignKey(f"{table}.id", ondelete="CASCADE")


def terms():
    return mapped_column(ARRAY(sa.Text), server_default=sa.text("'{}'::text[]"))


MODES = "work_mode IN ('remote','onsite','hybrid')"
SEARCH = """
setweight(to_tsvector('english'::regconfig, title), 'A') ||
setweight(to_tsvector('simple'::regconfig, company), 'B') ||
setweight(jsonb_to_tsvector('simple'::regconfig, skills_json, '["string"]'::jsonb), 'B') ||
setweight(to_tsvector('english'::regconfig, description), 'C')
"""


class Internship(Base):
    __tablename__ = "internships"
    id: Mapped[UUID] = primary_id()
    source: Mapped[str]
    external_id: Mapped[str]
    title: Mapped[str]
    company: Mapped[str]
    location: Mapped[str | None]
    work_mode: Mapped[str | None]
    stipend_min_inr: Mapped[int | None]
    stipend_max_inr: Mapped[int | None]
    duration_months: Mapped[int | None]
    skills_json: Mapped[list[str]] = mapped_column(JSONB, server_default=sa.text("'[]'::jsonb"))
    description: Mapped[str]
    apply_url: Mapped[str]
    content_hash: Mapped[str]
    embedding = mapped_column(Vector(1536), nullable=True)
    search_tsv = mapped_column(TSVECTOR, sa.Computed(SEARCH, persisted=True), nullable=False)
    posted_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]
    is_active: Mapped[bool] = mapped_column(server_default=sa.true())
    updated_at: Mapped[datetime] = created_time()
    __table_args__ = (
        sa.UniqueConstraint("source", "external_id", name="uq_internships_source_external"),
        sa.CheckConstraint(MODES, name="ck_internships_mode"),
        sa.CheckConstraint("stipend_min_inr >= 0 AND stipend_max_inr >= 0 AND "
                           "stipend_max_inr >= stipend_min_inr", name="ck_internships_stipend"),
        sa.CheckConstraint("duration_months > 0", name="ck_internships_duration"),
        sa.CheckConstraint("jsonb_typeof(skills_json) = 'array' AND "
                           "NOT jsonb_path_exists(skills_json, '$[*] ? (@.type() != \"string\")')",
                           name="ck_internships_skills"),
        sa.Index("ix_internships_cosine", "embedding", postgresql_using="hnsw",
                 postgresql_ops={"embedding": "vector_cosine_ops"}),
        sa.Index("ix_internships_search", "search_tsv", postgresql_using="gin"),
        sa.Index("ix_internships_filter", "is_active", "work_mode", "stipend_min_inr"),
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = primary_id()
    auth_subject: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = created_time()


class UserPreference(Base):
    __tablename__ = "user_preferences"
    user_id: Mapped[UUID] = mapped_column(owner_id("users"), primary_key=True)
    skills: Mapped[list[str]] = terms()
    target_roles: Mapped[list[str]] = terms()
    min_stipend_inr: Mapped[int | None]
    preferred_locations: Mapped[list[str]] = terms()
    work_mode: Mapped[str | None]
    resume_summary: Mapped[str | None]
    __table_args__ = (
        sa.CheckConstraint(MODES, name="ck_preferences_mode"),
        sa.CheckConstraint("min_stipend_inr >= 0", name="ck_preferences_stipend"),
    )


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[UUID] = primary_id()
    user_id: Mapped[UUID] = mapped_column(owner_id("users"), index=True)
    created_at: Mapped[datetime] = created_time()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[UUID] = primary_id()
    conversation_id: Mapped[UUID] = mapped_column(owner_id("conversations"))
    turn_id: Mapped[UUID]
    sequence: Mapped[int]
    role: Mapped[str]
    content: Mapped[str]
    tool_calls_json: Mapped[list[dict]] = mapped_column(JSONB, server_default=sa.text("'[]'::jsonb"))
    created_at: Mapped[datetime] = created_time()
    __table_args__ = (
        sa.UniqueConstraint("conversation_id", "sequence", name="uq_messages_order"),
        sa.CheckConstraint("role IN ('user','assistant','tool')", name="ck_messages_role"),
    )


class UserInteraction(Base):
    __tablename__ = "user_interactions"
    id: Mapped[UUID] = primary_id()
    user_id: Mapped[UUID] = mapped_column(owner_id("users"))
    internship_id: Mapped[UUID] = mapped_column(owner_id("internships"))
    event_type: Mapped[str]
    created_at: Mapped[datetime] = created_time()
    __table_args__ = (
        sa.CheckConstraint("event_type IN ('view','click','save','dismiss')", name="ck_interactions_event"),
        sa.Index("ix_interactions_history", "user_id", "internship_id", "event_type"),
    )
