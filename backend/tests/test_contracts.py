import json
import sqlite3
from contextlib import closing
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.contracts import (
    RecordFeedback,
    SearchInternships,
    response_text_format,
    responses_tools,
    validate_turn,
)
from app.search import RRF

VALID_SEARCH = {
    "query": "Python",
    "min_stipend_inr": 10000,
    "work_mode": "remote",
    "locations": [],
    "skills": [],
    "limit": 10,
}
VERIFIED = UUID(int=1)


@pytest.mark.parametrize(
    "change",
    [
        {"limit": "10"},
        {"limit": 21},
        {"min_stipend_inr": "10000"},
        {"skills": ["Python"] * 65},
        {"work_mode": "invalid"},
        {"unknown": True},
    ],
)
def test_search_contract_rejects_invalid_json(change):
    with pytest.raises(ValidationError):
        SearchInternships.model_validate_json(json.dumps(VALID_SEARCH | change))


def test_phase_one_schemas_are_strict_and_fields_are_required():
    tool_list = responses_tools()
    assert len(tool_list) == 4
    for tool in tool_list:
        assert tool["strict"]
        assert tool["parameters"]["additionalProperties"] is False
        assert set(tool["parameters"]["required"]) == set(
            tool["parameters"]["properties"]
        )
    assert response_text_format()["schema"]["additionalProperties"] is False
    without_null_field = {
        key: value for key, value in VALID_SEARCH.items() if key != "min_stipend_inr"
    }
    with pytest.raises(ValidationError):
        SearchInternships.model_validate_json(json.dumps(without_null_field))
    with pytest.raises(ValidationError):
        RecordFeedback.model_validate_json(
            json.dumps(
                {
                    "user_id": str(VERIFIED),
                    "internship_id": "malformed",
                    "event_type": "save",
                }
            )
        )


@pytest.mark.parametrize(
    ("outcome", "ids", "evidence"),
    [
        ("recommendations", [str(UUID(int=9))], frozenset({VERIFIED})),
        ("recommendations", [str(VERIFIED), str(VERIFIED)], frozenset({VERIFIED})),
        ("recommendations", [str(VERIFIED)], frozenset()),
        ("recommendations", [], frozenset({VERIFIED})),
        ("no_matches", [str(VERIFIED)], frozenset({VERIFIED})),
    ],
)
def test_anti_hallucination_guard_rejects_unverified_drafts(outcome, ids, evidence):
    with pytest.raises(ValidationError):
        validate_turn(json.dumps({"outcome": outcome, "internship_ids": ids}), evidence)


def test_anti_hallucination_guard_accepts_only_verified_recommendations_and_empty_state():
    found = validate_turn(
        json.dumps(
            {
                "outcome": "recommendations",
                "internship_ids": [str(VERIFIED)],
            }
        ),
        frozenset({VERIFIED}),
    )
    empty = validate_turn('{"outcome":"no_matches","internship_ids":[]}', frozenset())
    assert found.internship_ids == [VERIFIED]
    assert not empty.internship_ids


def test_rrf_votes_use_independent_ranks_and_break_ties_by_id():
    # Execute the window and fusion CTEs from the contract on fixed candidate sets.
    votes = RRF.text.split("), votes AS (", 1)[1].split(
        "SELECT e.id AS internship_id", 1
    )[0]
    fixture = """
        WITH lexical(id, relevance) AS (VALUES ('b', 1), ('a', 1), ('c', 0.5)),
             semantic(id, distance) AS (VALUES ('d', 0.1), ('b', 0.2)),
             votes AS (
    """
    with closing(sqlite3.connect(":memory:")) as conn:
        scores = dict(conn.execute(f"{fixture}{votes}SELECT id, rrf FROM fusion"))
    assert scores == pytest.approx({"a": 1 / 61, "b": 2 / 62, "c": 1 / 63, "d": 1 / 61})
