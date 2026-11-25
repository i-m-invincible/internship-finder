"""Small deterministic Responses double. It only sees the production prompt and tool outputs."""

import json
import re
from types import SimpleNamespace

from app.contracts import ResumeProfile
from fixtures import ROLES
from openai.types.responses import ResponseFunctionToolCall


def role_for(text):
    return next(
        (
            r
            for r in ROLES
            if any(
                re.search(r"\b" + re.escape(term.lower()) + r"\b", text)
                for term in [*r["titles"], *r["skills"]]
            )
        ),
        None,
    )


def parse_resume(args):
    text = args.resume_text.lower()
    role = role_for(text)
    year = re.search(r"\b20\d\d\b", text)
    return ResumeProfile(
        skills=[s for r in ROLES for s in r["skills"] if s in text],
        target_roles=role["titles"][:1] if role else [],
        grad_year=int(year[0]) if year else None,
    )


def searches(message, context):
    text = message.lower()
    role = role_for(text)
    previous = context["previous_effective_search"] or {}
    saved = context["saved_preferences"]
    query = (
        role["titles"][0]
        if role
        else previous.get("query") or next(iter(saved.get("target_roles", [])), None)
    )
    if not query:
        return []
    floor = previous.get("min_stipend_inr", saved.get("min_stipend_inr"))
    match = re.search(r"(\d+)\s*(k\b|lakh)", text)
    if match:
        floor = int(match[1]) * (1000 if match[2] == "k" else 100000)
        floor += int("above" in text)
    if "paid only" in text or "skip unpaid" in text:
        floor = 1
    mode = previous.get("work_mode", saved.get("work_mode"))
    for value in ["remote", "hybrid", "onsite"]:
        if value in text and "including" not in text:
            mode = value
    cities = previous.get("locations", saved.get("preferred_locations", []))
    if "anywhere" in text or "remove the city" in text:
        cities = []
    if "drop the onsite" in text:
        mode = None
    for city in [
        "bengaluru",
        "hyderabad",
        "chennai",
        "pune",
        "mumbai",
        "noida",
        "leh",
        "kochi",
        "antarctica",
    ]:
        if city in text.replace("bangalore", "bengaluru"):
            cities = [city]
    args = {
        "query": query,
        "work_mode": mode,
        "locations": cities,
        "min_stipend_inr": floor,
        "skills": previous.get("skills", []),
        "limit": 10,
    }
    if "or remote" in text and cities:
        return [
            dict(args, work_mode=None),
            dict(args, work_mode="remote", locations=[]),
        ]
    return [args]


def draft(instructions, items):
    context = json.loads(items[0]["content"])
    message = json.loads(items[1]["content"])["message"]
    outputs = [
        json.loads(item["output"])
        for item in items
        if item.get("type") == "function_call_output"
    ]
    calls = []
    if "resume:" in message.lower():
        calls.append(("parse_resume_profile", {"resume_text": message}))
    calls.extend(("search_internships", args) for args in searches(message, context))
    if len(outputs) < len(calls):
        name, args = calls[len(outputs)]
        call = ResponseFunctionToolCall(
            name=name,
            arguments=json.dumps(args),
            call_id=f"offline-{len(outputs)}",
            type="function_call",
        )
        return SimpleNamespace(status="completed", output=[call], output_text="")
    ids = list(
        dict.fromkeys(
            row["internship_id"] for out in outputs for row in out.get("listings", [])
        )
    )[:3]
    outcome = "recommendations" if ids else "no_matches" if calls else "clarify_query"
    return SimpleNamespace(
        status="completed",
        output=[],
        output_text=json.dumps({"outcome": outcome, "internship_ids": ids}),
    )
