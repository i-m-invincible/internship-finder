from uuid import uuid4

import pytest

from app.agent import responses
from app.api.auth import STUDENT_COOKIE


@pytest.fixture
def free_mode(monkeypatch):
    monkeypatch.setenv("FREE_LAUNCH", "1")
    monkeypatch.setenv(
        "BROWSER_SESSION_SECRET", "fixture-signing-key-only-for-this-test"
    )

    def unexpected_model_call():
        pytest.fail("The free deployment must not call the model")

    monkeypatch.setattr(responses, "client", unexpected_model_call)


def new_session(api):
    result = api.post("/api/browser-session")
    assert result.status_code == 200
    cookie = result.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
    return result.json()["student_id"], {
        "Cookie": f"{STUDENT_COOKIE}={result.cookies[STUDENT_COOKIE]}"
    }


def test_free_sessions_use_live_listings_and_isolate_shortlists(
    api, add_job, free_mode
):
    higher_pay = str(add_job(1, stipend_min_inr=27000))
    lower_pay = str(add_job(2, stipend_min_inr=17000))
    add_job(3, work_mode="hybrid")
    assert api.get("/api/config").json() == {"auth": None, "browser_sessions": True}
    assert api.get("/api/internships/saved").status_code == 401
    assert (
        api.post(
            "/api/browser-session", headers={"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )

    student, headers = new_session(api)
    assert api.get("/api/config", headers=headers).json()["student_id"] == student
    assert (
        api.post("/api/browser-session", headers=headers).json()["student_id"]
        == student
    )

    def chat(message, **kwargs):
        result = api.post(
            "/api/chat",
            headers=headers,
            json={"message": message, "turn_id": str(uuid4()), **kwargs},
        )
        assert result.status_code == 200
        return result.json()

    initial = chat("Find remote Python internships")
    assert set(initial["internship_ids"]) == {higher_pay, lower_pay}
    trace_path = f"/api/turns/{initial['turn_id']}/telemetry"
    trace = api.get(trace_path, headers=headers).json()
    assert trace["complete"] and trace["verified_ids"] == initial["internship_ids"]
    (call,) = trace["calls"]
    assert call["name"] == "search_internships" and call["status"] == "ok"
    assert call["filters"]["work_mode"] == "remote"
    assert call["retrieval_mode"] == "lexical" and call["result_count"] == 2
    assert call["elapsed_ms"] >= 0
    follow_up = chat(
        "At least ₹25,000/month", conversation_id=initial["conversation_id"]
    )
    assert follow_up["internship_ids"] == [higher_pay]
    assert (
        api.post(
            "/api/interactions",
            headers=headers,
            json={"internship_id": higher_pay, "event_type": "save"},
        ).status_code
        == 201
    )
    assert (
        len(api.get("/api/internships/saved", headers=headers).json()["listings"]) == 1
    )
    _, other = new_session(api)
    assert api.get(trace_path, headers=other).json() == {
        "complete": False,
        "verified_ids": [],
        "calls": [],
    }
    assert api.get(trace_path).status_code == 401
    operator = api.get("/api/operator", headers=headers).json()
    assert operator["skills"] == ["python", "fastapi", "postgresql"]
    assert operator["saved_count"] == 1 and operator["dismissed_count"] == 0
    assert not api.get("/api/internships/saved", headers=other).json()["listings"]
    assert (
        api.post(
            "/api/interactions",
            headers=other,
            json={"internship_id": higher_pay, "event_type": "dismiss"},
        ).status_code
        == 403
    )
    assert (
        api.request("DELETE", "/api/browser-session", headers=headers).status_code
        == 204
    )


def test_free_resume_extracts_explicit_facts(api, free_mode):
    _, headers = new_session(api)
    result = api.post(
        "/api/chat",
        headers=headers,
        json={
            "turn_id": str(uuid4()),
            "message": "Parse my resume",
            "resume_text": (
                "Built Python and React projects in 2024.\n"
                "Expected graduation: 2028.\nTarget role: frontend intern.\n"
                "Contact: sample@example.org"
            ),
        },
    )
    assert result.status_code == 200
    assert result.json()["outcome"] == "profile_parsed"
    assert result.json()["profile"] == {
        "skills": ["python", "react"],
        "grad_year": 2028,
        "target_roles": ["frontend"],
    }
    assert "sample@example.org" not in result.text
    trace = api.get(f"/api/turns/{result.json()['turn_id']}/telemetry", headers=headers)
    assert trace.json()["calls"][0]["name"] == "parse_resume_profile"
    assert trace.json()["calls"][0]["filters"] is None
    assert "sample@example.org" not in trace.text and "graduation" not in trace.text


def test_split_deployment_preserves_browser_session(api, add_job, free_mode, monkeypatch):
    add_job(1)
    origin = "https://finder.example.org"
    monkeypatch.setenv("FRONTEND_ORIGIN", origin)
    headers = {"Origin": origin, "Sec-Fetch-Site": "same-origin"}

    session = api.post("/api/browser-session", headers=headers)
    assert session.status_code == 200
    assert "domain=" not in session.headers["set-cookie"].lower()
    token = session.cookies[STUDENT_COOKIE]
    headers["Cookie"] = f"{STUDENT_COOKIE}={token}"

    body = {"message": "Find remote Python internships", "turn_id": str(uuid4())}
    reply = api.post("/api/chat", headers=headers, json=body)
    assert reply.status_code == 200
    assert reply.json()["outcome"] == "recommendations"
    saved = api.get("/api/internships/saved", headers=headers)
    for response in (session, reply, saved):
        assert response.headers["Cache-Control"] == "no-store"

    sibling = headers | {
        "Origin": "https://elsewhere.example.org",
        "X-Forwarded-Host": "elsewhere.example.org",
    }
    assert api.post("/api/chat", headers=sibling, json=body).status_code == 403
    crossing = headers | {"Sec-Fetch-Site": "cross-site"}
    assert api.post("/api/chat", headers=crossing, json=body).status_code == 403


def test_guest_preferences_survive_session_refresh_and_can_be_cleared(api, free_mode):
    _, headers = new_session(api)
    patch = {
        "skills": ["react"],
        "target_roles": None,
        "min_stipend_inr": 15000,
        "preferred_locations": None,
        "work_mode": "onsite",
        "resume_summary": None,
    }
    updated = api.post(
        "/api/chat",
        headers=headers,
        json={
            "message": "Save my preferences",
            "turn_id": str(uuid4()),
            "preference_patch": patch,
        },
    )
    assert updated.json()["outcome"] == "preferences_saved"
    assert api.post("/api/browser-session", headers=headers).status_code == 200
    prefs = api.get("/api/operator", headers=headers).json()
    assert prefs["skills"] == ["react"] and prefs["work_mode"] == "onsite"
    assert (
        api.post(
            "/api/operator/clear", headers=headers, json={"fields": ["skills"]}
        ).status_code
        == 422
    )
    response = api.post(
        "/api/operator/clear",
        headers=headers,
        json={"fields": ["min_stipend_inr", "work_mode"]},
    )
    assert response.json() == {"applied": True}
    prefs = api.get("/api/operator", headers=headers).json()
    assert prefs["work_mode"] is None and prefs["min_stipend_inr"] is None
    assert prefs["skills"] == ["react"]
