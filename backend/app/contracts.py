"""Wire contracts and local validation for Responses API tool dispatch."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)
from pydantic_core import PydanticCustomError

MODEL = "gpt-6.2-sol"
Mode = Literal["remote", "onsite", "hybrid"]
Event = Literal["view", "click", "save", "dismiss"]
Outcome = Literal[
    "recommendations",
    "no_matches",
    "clarify_query",
    "profile_parsed",
    "preferences_saved",
    "feedback_recorded",
]
Term = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)
]
Terms = Annotated[list[Term], Field(max_length=64)]
Money = Annotated[int, Field(ge=0, le=2_147_483_647)]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class ParseResumeProfile(Contract):
    resume_text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60000)
    ]


class ResumeProfile(Contract):
    skills: Terms
    grad_year: Annotated[int, Field(ge=1900, le=2100)] | None
    target_roles: Terms


class SearchInternships(Contract):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
    ]
    min_stipend_inr: Money | None
    work_mode: Mode | None
    locations: Terms
    skills: Terms
    limit: Annotated[int, Field(ge=1, le=20)]


class Listing(Contract):
    internship_id: UUID
    title: str
    company: str
    location: str | None
    work_mode: Mode | None
    stipend_min_inr: Money | None
    stipend_max_inr: Money | None
    apply_url: str
    score: float


class SearchResult(Contract):
    listings: Annotated[list[Listing], Field(max_length=20)]


class PreferencePatch(Contract):
    """Null leaves a field unchanged. Empty arrays clear list preferences."""

    skills: Terms | None
    target_roles: Terms | None
    min_stipend_inr: Money | None
    preferred_locations: Terms | None
    work_mode: Mode | None
    resume_summary: Annotated[str, Field(max_length=2000)] | None

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("provide at least one preference")
        return self


class SaveUserPreference(Contract):
    user_id: UUID
    preference_patch: PreferencePatch


class RecordFeedback(Contract):
    user_id: UUID
    internship_id: UUID
    event_type: Event


class WriteAck(Contract):
    applied: Literal[True]


class AgentTurnResponse(Contract):
    outcome: Outcome
    internship_ids: Annotated[list[UUID], Field(max_length=20)]

    @model_validator(mode="after")
    def check_evidence(self, info: ValidationInfo) -> Self:
        allowed = (info.context or {}).get("verified_ids")
        if not isinstance(allowed, frozenset):
            raise PydanticCustomError(
                "missing_evidence", "server search evidence is required"
            )
        ids = set(self.internship_ids)
        if ids - allowed or len(ids) != len(self.internship_ids):
            raise ValueError("unverified or duplicate internship ID")
        if bool(ids) != (self.outcome == "recommendations"):
            raise ValueError(
                "recommendations require IDs and other outcomes require an empty list"
            )
        return self


TOOL_CONTRACTS: dict[str, tuple[type[Contract], type[Contract], str]] = {
    "parse_resume_profile": (
        ParseResumeProfile,
        ResumeProfile,
        "Extract supported facts from a resume.",
    ),
    "search_internships": (
        SearchInternships,
        SearchResult,
        "Retrieve eligible ranked internships.",
    ),
    "save_user_preference": (
        SaveUserPreference,
        WriteAck,
        "Apply an explicitly requested profile change.",
    ),
    "record_feedback": (
        RecordFeedback,
        WriteAck,
        "Record a student interaction with a listing.",
    ),
}


def responses_tools() -> list[dict]:
    return [
        {
            "type": "function",
            "name": name,
            "description": description,
            "strict": True,
            "parameters": arguments.model_json_schema(),
        }
        for name, (arguments, _, description) in TOOL_CONTRACTS.items()
    ]


def response_text_format() -> dict:
    return {
        "type": "json_schema",
        "name": "agent_turn",
        "strict": True,
        "schema": AgentTurnResponse.model_json_schema(),
    }


def validate_turn(payload: str, verified_ids: frozenset[UUID]) -> AgentTurnResponse:
    return AgentTurnResponse.model_validate_json(
        payload, context={"verified_ids": verified_ids}
    )
