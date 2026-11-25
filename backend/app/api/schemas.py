from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.contracts import (
    Contract,
    Event,
    Listing,
    Mode,
    Money,
    Outcome,
    PreferencePatch,
    ResumeProfile,
    Terms,
)

WireUUID = Annotated[UUID, Field(strict=False)]
MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60000)
]
QueryText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
]
SearchLimit = Annotated[int, Field(ge=1, le=20)]


class InteractionRequest(Contract):
    internship_id: WireUUID
    event_type: Event


class ChatRequest(Contract):
    turn_id: WireUUID
    conversation_id: WireUUID | None = None
    message: MessageText
    resume_text: MessageText | None = None
    preference_patch: PreferencePatch | None = None
    save_resume_profile: bool = False
    feedback: InteractionRequest | None = None


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: QueryText | None = None
    min_stipend_inr: Money | None = None
    work_mode: Mode | None = None
    locations: Terms | None = None
    skills: Terms = Field(default_factory=list)
    limit: SearchLimit = 10
    use_saved_preferences: bool = True


class Suggestion(Contract):
    message: str
    actions: list[
        Literal[
            "lower_stipend_floor",
            "expand_locations",
            "allow_any_work_mode",
            "broaden_query",
            "clarify_role",
            "retry_search",
        ]
    ]


class ChatReply(Contract):
    conversation_id: UUID
    turn_id: UUID
    outcome: Outcome
    internship_ids: list[UUID]
    listings: list[Listing]
    message: str
    suggestion: Suggestion | None
    profile: ResumeProfile | None
    match_reasons: dict[UUID, list[str]] = Field(default_factory=dict)


class StudentAuthConfig(Contract):
    url: str
    publishable_key: str


class PublicConfig(Contract):
    auth: StudentAuthConfig | None
    browser_sessions: bool = False
    student_id: UUID | None = None


class BrowserSession(Contract):
    student_id: UUID
