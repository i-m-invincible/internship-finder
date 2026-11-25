import json
from collections import deque
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
import sqlalchemy as sa
from conftest import FIND_URL
from openai import OpenAI

from app.agent import responses, store
from app.contracts import MODEL, response_text_format, responses_tools
from app.db.models import Internship, Message, UserInteraction, UserPreference

CHAT = "/api/chat"
SEARCH = {
    "query": "Python",
    "min_stipend_inr": None,
    "work_mode": None,
    "locations": ["Bangalore"],
    "skills": [],
    "limit": 10,
}
PROFILE = {
    "skills": ["ML", "Python", "Kubernetes"],
    "grad_year": 2027,
    "target_roles": ["AI intern"],
}


def call(name, call_id, arguments):
    return {
        "type": "function_call",
        "id": f"fc_{call_id}",
        "call_id": call_id,
        "name": name,
        "arguments": json.dumps(arguments),
        "status": "completed",
    }


def message(payload):
    return {
        "type": "message",
        "role": "assistant",
        "id": f"msg_{uuid4().hex}",
        "status": "completed",
        "content": [
            {"type": "output_text", "text": json.dumps(payload), "annotations": []}
        ],
    }


def answer(outcome, *internship_ids):
    return [
        message(
            {
                "outcome": outcome,
                "internship_ids": [str(item) for item in internship_ids],
            }
        )
    ]


def post_turn(api, headers, **fields):
    return api.post(
        CHAT,
        headers=headers,
        json={"turn_id": str(uuid4()), "message": "Find Python internships", **fields},
    )


def search_output(payload, call_id):
    return json.loads(
        next(
            item["output"]
            for item in payload["input"]
            if item.get("type") == "function_call_output" and item["call_id"] == call_id
        )
    )


def context(payload):
    return json.loads(payload["input"][0]["content"])


@pytest.fixture
def model(monkeypatch):
    steps = deque()

    def handler(request):
        assert request.url.path == "/v1/responses"
        payload = json.loads(request.content)
        assert payload["model"] == MODEL
        assert payload["reasoning"] == {"effort": "medium"}
        assert payload["store"] is False
        if payload.get("tools"):
            assert payload["tools"] == responses_tools()
            assert payload["text"]["format"] == response_text_format()
        step = steps.popleft()
        output = step(payload) if callable(step) else step
        return httpx.Response(
            200,
            json={
                "object": "response",
                "id": f"resp_{uuid4().hex}",
                "status": "completed",
                "created_at": 0,
                "model": MODEL,
                "output": output,
            },
        )

    with OpenAI(
        api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as sdk:
        monkeypatch.setattr(responses, "client", lambda: sdk)
        yield steps
    assert not steps


def test_chat_continues_reasoning_and_refines_search(api, db, bearer, add_job, model):
    job = add_job(1, stipend_min_inr=25000)
    unpaid = add_job(2, stipend_min_inr=0, stipend_max_inr=0, work_mode="hybrid")
    reasoning = {
        "type": "reasoning",
        "id": "rs_plan",
        "summary": [],
        "encrypted_content": "opaque",
    }
    search_call = call("search_internships", "first", SEARCH)

    def first_result(payload):
        assert reasoning in payload["input"]
        assert search_call in payload["input"]
        assert [
            item["internship_id"]
            for item in search_output(payload, "first")["listings"]
        ] == [str(job), str(unpaid)]
        return answer("recommendations", unpaid, job)

    model.extend([[reasoning, search_call], first_result])
    headers = bearer()
    first = post_turn(api, headers)
    assert first.status_code == 200, first.text
    first_reply = first.json()
    assert first_reply["internship_ids"] == [str(unpaid), str(job)]
    assert first_reply["listings"][0]["apply_url"] == "https://example.org/roles/2"

    def follow_up(payload):
        effective = context(payload)["previous_effective_search"]
        assert effective == SEARCH | {"locations": ["bengaluru"]}
        return [
            call(
                "search_internships",
                "followup",
                effective | {"work_mode": "remote", "min_stipend_inr": 25000},
            )
        ]

    def follow_up_result(payload):
        assert [
            entry["internship_id"]
            for entry in search_output(payload, "followup")["listings"]
        ] == [str(job)]
        return answer("recommendations", job)

    model.extend([follow_up, follow_up_result])
    request = {
        "conversation_id": first_reply["conversation_id"],
        "turn_id": str(uuid4()),
        "message": "Remote only, and at least INR 25,000 per month.",
    }
    second = post_turn(api, headers, **request)
    assert second.status_code == 200, second.text
    assert second.json()["internship_ids"] == [str(job)]
    assert second.json()["match_reasons"][str(job)] == [
        "Matches your Bengaluru location filter",
        "Matches your remote work mode filter",
        "Meets your monthly stipend minimum",
    ]
    assert post_turn(api, headers, **request).json() == second.json()

    model.append(answer("recommendations", job))
    prior_hit = post_turn(
        api,
        headers,
        conversation_id=request["conversation_id"],
        message="Show the last one again.",
    )
    assert prior_hit.json()["internship_ids"] == [str(job)]

    with db.begin() as conn:
        conn.execute(
            sa.update(Internship)
            .where(Internship.id == job)
            .values(expires_at=datetime.now(UTC))
        )
    stale = post_turn(api, headers, **request).json()
    assert stale["internship_ids"] == []
    assert stale["suggestion"]["actions"] == ["retry_search"]


def test_cross_conversation_ids_and_empty_search_cannot_be_recommended(
    api, bearer, add_job, model
):
    job = add_job(1)
    headers = bearer()
    model.extend(
        [[call("search_internships", "search", SEARCH)], answer("recommendations", job)]
    )
    first = post_turn(api, headers).json()

    cross_user = post_turn(
        api, bearer("attacker"), conversation_id=first["conversation_id"]
    )
    assert cross_user.status_code == 404

    model.extend([answer("recommendations", job)] * 2)
    other_conversation = post_turn(api, headers, message=f"Show this ID: {job}")
    assert other_conversation.json()["outcome"] == "clarify_query"
    assert str(job) not in other_conversation.text

    def false_hit(payload):
        assert search_output(payload, "empty") == {"listings": []}
        return answer("recommendations", job)

    model.extend(
        [
            [call("search_internships", "empty", SEARCH | {"min_stipend_inr": 200000})],
            false_hit,
        ]
    )
    empty = post_turn(
        api,
        headers,
        conversation_id=first["conversation_id"],
        message="Raise the floor to 200,000.",
    )
    assert empty.json()["outcome"] == "no_matches"
    assert empty.json()["listings"] == []
    assert "lower_stipend_floor" in empty.json()["suggestion"]["actions"]


def test_preferences_require_matching_consent_and_apply_to_search(
    api, db, bearer, add_job, model
):
    job = add_job(1, stipend_min_inr=25000)
    add_job(2, location="pune", work_mode="onsite")
    patch = {
        "skills": ["PYTHON"],
        "target_roles": ["Python"],
        "min_stipend_inr": 25000,
        "preferred_locations": ["Bangalore"],
        "work_mode": "remote",
        "resume_summary": None,
    }

    def save(payload):
        return [
            call(
                "save_user_preference",
                "save",
                {"user_id": context(payload)["user_id"], "preference_patch": patch},
            )
        ]

    def rejected(payload):
        assert search_output(payload, "save") == {"error": "forbidden"}
        return answer("preferences_saved")

    model.extend([save, rejected, answer("clarify_query")])
    headers = bearer()
    denied = post_turn(api, headers)
    assert denied.json()["outcome"] == "clarify_query"
    with db.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(UserPreference)) == 0

    def saved(payload):
        assert search_output(payload, "save") == {"applied": True}
        return answer("preferences_saved")

    model.extend([save, saved])
    approved = post_turn(
        api, headers, message="Save my preferences", preference_patch=patch
    )
    assert approved.json()["outcome"] == "preferences_saved"
    direct = api.get(FIND_URL, headers=headers)
    assert [listing["internship_id"] for listing in direct.json()["listings"]] == [
        str(job)
    ]


def test_pending_feedback_recovers_atomically_and_executes_once(
    api, db, bearer, add_job, model, monkeypatch
):
    job = add_job(1)
    headers = bearer()
    assert (
        api.get(FIND_URL, headers=headers, params={"query": "Python"}).status_code
        == 200
    )
    action = {"internship_id": str(job), "event_type": "click"}
    assert (
        api.post("/api/interactions", headers=bearer("other"), json=action).status_code
        == 403
    )

    def feedback(payload, call_id="feedback-a"):
        return [
            call(
                "record_feedback",
                call_id,
                {"user_id": context(payload)["user_id"], **action},
            )
        ]

    def interrupt(*_):
        raise sa.exc.OperationalError(
            None, None, RuntimeError("interrupted"), connection_invalidated=True
        )

    model.append(feedback)
    request = {
        "turn_id": str(uuid4()),
        "message": "I clicked this listing",
        "feedback": action,
    }
    with monkeypatch.context() as interrupted:
        interrupted.setattr(store, "finish_receipt", interrupt)
        assert post_turn(api, headers, **request).status_code == 503
    with db.connect() as conn:
        receipt = conn.execute(
            sa.select(Message.tool_calls_json).where(Message.role == "tool")
        ).scalar_one()[0]
        assert receipt["status"] == "pending"
        assert conn.scalar(sa.select(sa.func.count()).select_from(UserInteraction)) == 0

    def retry(payload):
        assert context(payload)["current_turn_receipts"] == [
            {
                "call_id": "feedback-a",
                "name": "record_feedback",
                "status": "ok",
                "output": {"applied": True},
            }
        ]
        return feedback(payload, call_id="feedback-b")

    model.extend([retry, answer("feedback_recorded")])
    recorded = post_turn(api, headers, **request)
    assert recorded.json()["outcome"] == "feedback_recorded"
    assert post_turn(api, headers, **request).json() == recorded.json()
    with db.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(UserInteraction)) == 1


def test_resume_extraction_and_private_message_storage(api, db, bearer, model):
    private_text = "Skills: Python and ML. Expected graduation: 2027. Target: AI intern. private-contact@example.org"
    profile = {
        "skills": ["machine learning", "python"],
        "grad_year": 2027,
        "target_roles": ["ai intern"],
    }

    def parse(payload):
        assert payload["text"]["format"]["name"] == "resume_profile"
        assert json.loads(payload["input"])["resume_text"] == private_text
        return [message(PROFILE)]

    headers = bearer()
    model.append(parse)
    response = api.post(
        "/api/resume/parse", headers=headers, json={"resume_text": private_text}
    )
    assert response.json() == profile

    def parsed(payload):
        assert search_output(payload, "parse") == profile
        return answer("profile_parsed")

    model.extend(
        [
            [
                call(
                    "parse_resume_profile",
                    "parse",
                    {"resume_text": "Skills: Python and ML."},
                )
            ],
            parse,
            parsed,
        ]
    )
    result = post_turn(api, headers, message=private_text)
    assert result.json()["profile"] == profile
    with db.connect() as conn:
        persisted = conn.execute(
            sa.select(Message.content, Message.tool_calls_json)
        ).all()
        assert "private-contact@example.org" not in repr(persisted)
        assert conn.scalar(sa.select(sa.func.count()).select_from(UserPreference)) == 0

    invalid = api.post(
        "/api/resume/parse",
        headers=headers,
        json={"resume_text": private_text, "extra": private_text},
    )
    assert invalid.status_code == 422
    assert private_text not in invalid.text


def test_pasted_resume_cannot_be_durable_search_arguments(api, db, bearer, model):
    paste = (
        "Skills: Python, ML. Education: B.Tech. Private email: candidate@example.org."
    )

    def denied(payload):
        assert search_output(payload, "copied") == {"error": "forbidden"}
        return answer("clarify_query")

    model.extend(
        [[call("search_internships", "copied", SEARCH | {"query": paste})], denied]
    )
    assert post_turn(api, bearer(), message=paste).status_code == 200
    with db.connect() as conn:
        persisted = conn.execute(
            sa.select(Message.content, Message.tool_calls_json)
        ).all()
        assert "candidate@example.org" not in repr(persisted)


def test_interrupted_older_turn_cannot_use_later_turn_evidence(
    api, bearer, add_job, model, monkeypatch
):
    job = add_job(1)
    headers = bearer()
    model.append(answer("clarify_query"))
    opened = post_turn(api, headers).json()
    old_request = {
        "conversation_id": opened["conversation_id"],
        "turn_id": str(uuid4()),
    }

    def interrupted(*_):
        raise sa.exc.OperationalError(None, None, RuntimeError("interrupted"))

    with monkeypatch.context() as pause:
        pause.setattr(responses, "request_draft", interrupted)
        assert post_turn(api, headers, **old_request).status_code == 503

    model.extend(
        [[call("search_internships", "newer", SEARCH)], answer("recommendations", job)]
    )
    later = post_turn(api, headers, conversation_id=opened["conversation_id"])
    assert later.json()["internship_ids"] == [str(job)]

    def unsafe_draft(payload):
        assert context(payload)["verified_candidates"] == []
        return answer("recommendations", job)

    model.extend([unsafe_draft, unsafe_draft])
    resumed = post_turn(api, headers, **old_request)
    assert resumed.json()["suggestion"]["actions"] == ["retry_search"]
    assert resumed.json()["internship_ids"] == []


def test_tool_argument_failure_is_typed_and_never_used_as_evidence(api, bearer, model):
    def failed(payload):
        assert search_output(payload, "bad-search") == {"error": "invalid_arguments"}
        return answer("recommendations", UUID(int=1))

    model.extend(
        [
            [call("search_internships", "bad-search", SEARCH | {"limit": "10"})],
            failed,
            answer("clarify_query"),
        ]
    )
    assert post_turn(api, bearer()).json()["listings"] == []
