"""A small, deterministic tool policy for deployments with no model service."""

import json
import re
from typing import Any

from openai.types.responses import (
    Response,
    ResponseFunctionToolCall,
    ResponseOutputItem,
    ResponseOutputMessage,
    ResponseOutputText,
)

from app.contracts import (
    Mode,
    Outcome,
    ParseResumeProfile,
    PreferencePatch,
    ResumeProfile,
    SearchInternships,
)
from app.normalize import SKILLS, key, keys, stipend

ROLES = (
    (
        r"\b(artificial intelligence|machine learning|computer vision|ai|ml)\b",
        'AI OR "machine learning" OR "computer vision"',
    ),
    (
        r"\b(front[ -]?end|web development|ui engineering)\b",
        'frontend OR "front end" OR react',
    ),
    (
        r"\b(back[ -]?end|api development|server development)\b",
        'backend OR "back end" OR API',
    ),
    (r"\b(full[ -]?stack)\b", '"full stack" OR fullstack'),
    (
        r"\b(data science|data engineering|data analysis|analytics)\b",
        "data OR analytics",
    ),
    (
        r"\b(software engineering|software development|software|developer|swe)\b",
        "software OR engineering",
    ),
)
CITIES = (
    "bengaluru",
    "bangalore",
    "chennai",
    "delhi",
    "gurugram",
    "gurgaon",
    "hyderabad",
    "kolkata",
    "mumbai",
    "noida",
    "pune",
    "kochi",
    "san francisco",
    "foster city",
    "seattle",
    "austin",
    "london",
)
WORK_MODES: dict[str, Mode] = {
    "remote": "remote",
    "onsite": "onsite",
    "hybrid": "hybrid",
}
MINIMUM = re.compile(
    r"(?:₹|\binr\s*|\brs\.?\s*|\b(?:at least|minimum(?: stipend)?|above)\s*[:=]?\s*"
    r"(?:₹\s*|inr\s*)?)\s*([0-9][0-9,]{0,11}(?:\.[0-9]{1,2})?)\s*(k|lakh)?"
)


def mentions(text: str, terms: tuple[str, ...]) -> list[str]:
    return [
        term
        for term in terms
        if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text)
    ]


def parse_resume(args: ParseResumeProfile) -> ResumeProfile:
    text = args.resume_text.lower()
    year = re.search(
        r"\b(?:graduat(?:ion|e|ing)|class of)\D{0,24}(19\d{2}|20\d{2}|2100)\b", text
    )
    target = re.search(r"(?im)^\s*target roles?\s*:\s*([^\n]{1,128})", text)
    roles = (
        keys(
            mentions(
                target[1],
                (*SKILLS, "backend", "frontend", "software engineering", "ai intern"),
            )
        )
        if target
        else []
    )
    skills = mentions(text, (*SKILLS, "js", "ml", "fastapi", "postgresql"))
    return ResumeProfile(
        skills=keys(skills),
        target_roles=roles,
        grad_year=int(year[1]) if year else None,
    )


def plan_search(message: str, context: dict[str, Any]) -> SearchInternships | None:
    text = " ".join(message.lower().split())[:512]
    previous = context["previous_effective_search"] or {}
    saved = context["saved_preferences"]
    skills = mentions(text, (*SKILLS, "fastapi", "postgresql"))
    role = next((query for pattern, query in ROLES if re.search(pattern, text)), None)
    query = " OR ".join(f'"{term}"' for term in skills) if skills else role
    mode = previous.get("work_mode", saved.get("work_mode"))
    locations = previous.get("locations", saved.get("preferred_locations", []))
    floor = previous.get("min_stipend_inr", saved.get("min_stipend_inr"))
    refinement = False

    found_mode = re.search(r"\b(remote|wfh|on[ -]?site|hybrid)\b", text)
    if re.search(r"\bany (?:work )?mode\b", text):
        mode, refinement = None, True
    elif found_mode:
        mode, refinement = WORK_MODES[key(found_mode[1])], True

    found_cities = mentions(text, CITIES)
    if re.search(r"\b(any city|any location|anywhere|remove the city)\b", text):
        locations, refinement = [], True
    elif found_cities:
        locations, refinement = keys(found_cities), True

    amount = MINIMUM.search(text)
    if re.search(r"\b(any stipend|remove the stipend|no stipend minimum)\b", text):
        floor, refinement = None, True
    elif amount:
        number = amount[1] + (amount[2] or "")
        minimum, _ = stipend(f"INR {number}/month")
        if minimum is None:
            return None
        floor, refinement = minimum, True
    elif re.search(r"\b(paid only|skip unpaid|paid internships)\b", text):
        floor, refinement = 1, True

    if re.search(r"\b(broaden|broader search|any role)\b", text):
        query = "intern OR internship"
    elif not query and re.search(r"\b(profile|resume|my skills)\b", text):
        query = next(
            iter(saved.get("target_roles", []) or saved.get("skills", [])), None
        )
    elif not query and (
        refinement or re.search(r"\b(retry|last search|more results)\b", text)
    ):
        query = previous.get("query") or "intern OR internship"
    elif not query and re.search(r"\b(find|show|search)\b.*\binternships?\b", text):
        query = "intern OR internship"

    if query is None:
        return None
    return SearchInternships(
        query=query,
        work_mode=mode,
        locations=locations,
        min_stipend_inr=floor,
        skills=previous.get("skills", []),
        limit=10,
    )


def response_with(item: ResponseOutputItem) -> Response:
    return Response(
        id="free-draft",
        created_at=0.0,
        model="keyword-search",
        object="response",
        output=[item],
        parallel_tool_calls=False,
        status="completed",
        tool_choice="auto",
        tools=[],
    )


def tool(name: str, arguments: dict[str, Any]) -> Response:
    call = ResponseFunctionToolCall(
        type="function_call",
        name=name,
        call_id=f"free-{name}",
        arguments=json.dumps(arguments),
    )
    return response_with(call)


def final(outcome: Outcome, internship_ids: list[str] | None = None) -> Response:
    text = ResponseOutputText(
        type="output_text",
        text=json.dumps({"outcome": outcome, "internship_ids": internship_ids or []}),
        annotations=[],
    )
    message = ResponseOutputMessage(
        type="message",
        id="free-final",
        role="assistant",
        status="completed",
        content=[text],
    )
    return response_with(message)


def draft(items: list[dict[str, Any]]) -> Response:
    context = json.loads(items[0]["content"])
    request = json.loads(items[1]["content"])
    outputs = {
        item["call_id"]: json.loads(item["output"])
        for item in items
        if item.get("type") == "function_call_output"
    }
    resolved = {
        row["name"] for row in context["current_turn_receipts"] if row["status"] == "ok"
    }
    message = request["message"]
    resume = request["resume_text"] or (
        message if message.lower().startswith("resume:") else None
    )
    parse_call = "parse_resume_profile"
    if resume and parse_call not in resolved and f"free-{parse_call}" not in outputs:
        return tool(parse_call, {"resume_text": resume[:512]})

    for item in reversed(items[2:]):
        if item.get("role") == "developer" and item["content"].startswith(
            '{"authorized_preference_patch"'
        ):
            context.update(json.loads(item["content"]))
            break
    patch = context["authorized_preference_patch"]
    if patch:
        return confirmed_action(
            "save_user_preference",
            "preferences_saved",
            resolved,
            outputs,
            {
                "user_id": context["user_id"],
                "preference_patch": {
                    field: patch.get(field) for field in PreferencePatch.model_fields
                },
            },
        )
    if context["authorized_feedback"]:
        return confirmed_action(
            "record_feedback",
            "feedback_recorded",
            resolved,
            outputs,
            {
                "user_id": context["user_id"],
                **context["authorized_feedback"],
            },
        )
    if resume:
        if parse_call in resolved or "skills" in outputs.get(f"free-{parse_call}", {}):
            return final("profile_parsed")
        return final("clarify_query")

    search = outputs.get("free-search_internships")
    if search is not None:
        if "listings" not in search:
            return final("clarify_query")
        ids = [listing["internship_id"] for listing in search["listings"][:5]]
        return final("recommendations" if ids else "no_matches", ids)
    args = plan_search(message, context)
    return (
        tool("search_internships", args.model_dump())
        if args
        else final("clarify_query")
    )


def confirmed_action(
    name: str,
    outcome: Outcome,
    resolved: set[str],
    outputs: dict[str, Any],
    args: dict[str, Any],
) -> Response:
    if name in resolved:
        return final(outcome)
    result = outputs.get(f"free-{name}")
    if result is None:
        return tool(name, args)
    return final(outcome if result.get("applied") is True else "clarify_query")
