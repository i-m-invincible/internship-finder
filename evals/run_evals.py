"""Run from any directory with the locked backend development environment."""

import argparse
import hashlib
import json
import math
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import mean
from time import perf_counter_ns
from unittest.mock import patch
from uuid import UUID

import sqlalchemy as sa
from pydantic import ValidationError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

import offline
from app.agent import orchestrator, responses, store
from app.api.schemas import ChatRequest
from app.contracts import MODEL, SearchInternships, validate_turn
from app.db.models import User
from fixtures import DB, ROLES, database, embedding, stable_id

GOLD = HERE / "golden_queries.jsonl"
HYBRID = (DB / "hybrid_search.sql").read_text()
# Use the same eligibility, ranking expressions and candidate budgets for each ablation.
BRANCHES, separator, _ = HYBRID.partition("), votes AS (")
if not separator:
    raise RuntimeError("Hybrid SQL changed: review the ablation boundary")
QUERIES = {
    "FTS": BRANCHES + ") SELECT id FROM lexical ORDER BY relevance DESC, id LIMIT 10",
    "Vector": BRANCHES + ") SELECT id FROM semantic ORDER BY distance, id LIMIT 10",
    "Hybrid + personalisation": HYBRID,
}


def latency(samples):
    ordered = sorted(samples)
    return {
        f"p{p}_ms": round(ordered[math.ceil(len(ordered) * p / 100) - 1], 3)
        for p in (50, 95)
    }


def rankings(conn, uid, case):
    result = {}
    for method, sql in QUERIES.items():
        branches = []
        start = perf_counter_ns()
        for plan in case["retrieval"]:
            args = SearchInternships.model_validate(plan)
            params = dict(
                args.model_dump(),
                user_id=uid,
                query_embedding=json.dumps(embedding(args.query)),
            )
            branches.append(conn.execute(sa.text(sql), params).scalars().all())
        # Round-robin distinct hits for an explicit OR split across tool calls.
        ranked = list(
            dict.fromkeys(row[i] for i in range(10) for row in branches if i < len(row))
        )[:10]
        elapsed = (perf_counter_ns() - start) / 1e6
        relevant = {stable_id(key) for key in case["relevant"]}
        ranks = [i for i, value in enumerate(ranked, 1) if value in relevant]
        result[method] = {
            "ids": list(map(str, ranked)),
            "recall": len(ranks) / len(relevant),
            "rr": 1 / min(ranks) if ranks else 0,
            "ms": elapsed,
        }
    return result


def read_cases():
    cases = [json.loads(line) for line in GOLD.read_text(encoding="utf8").splitlines()]
    keys = {r["key"] + "-" + s for r in ROLES for s in "abcd"}
    seen = set()
    for case in cases:
        if (
            case["id"] in seen
            or set(case["relevant"]) - keys
            or (case.get("prior") is not None and case["prior"] not in seen)
        ):
            raise ValueError(f"Invalid golden labels in {case['id']}")
        seen.add(case["id"])
    if len(cases) != 50:
        raise ValueError("Expected 50 scored turns")
    return cases


def wire_schema(payload):
    # Supply the proposed IDs only for the structural check. Grounding is scored separately.
    try:
        proposed = json.loads(payload)["internship_ids"]
        validate_turn(payload, frozenset(UUID(value) for value in proposed))
    except (ValueError, TypeError, KeyError, AttributeError, ValidationError):
        return False
    return True


def evaluate(engine, cases, live):
    results, sessions = [], {}
    original = responses.request_draft if live else offline.draft
    with ExitStack() as patches:
        patches.enter_context(patch("app.search.query_vector", embedding))
        if not live:
            patches.enter_context(
                patch("app.agent.tools.parse_resume", offline.parse_resume)
            )
        for case in cases:
            drafts = []

            def observe(instructions, items, captured=drafts):
                response = original(instructions, items)
                if not any(item.type == "function_call" for item in response.output):
                    captured.append(
                        response.output_text if response.status == "completed" else ""
                    )
                return response

            prior = case.get("prior")
            uid, conversation = (
                sessions[prior] if prior else (stable_id(case["id"] + "/user"), None)
            )
            with engine.begin() as conn:
                if not prior:
                    conn.execute(
                        sa.insert(User).values(id=uid, auth_subject=case["id"])
                    )
                if case.get("preferences"):
                    store.save_preferences(conn, uid, case["preferences"])
                for field, event in [("clicked", "click"), ("dismissed", "dismiss")]:
                    if field in case:
                        store.add_interaction(conn, uid, stable_id(case[field]), event)
                ir = rankings(conn, uid, case) if case["relevant"] else {}
            request = ChatRequest(
                message=case["message"],
                conversation_id=conversation,
                turn_id=stable_id(case["id"] + "/turn"),
            )
            with patch.object(responses, "request_draft", observe):
                start = perf_counter_ns()
                reply = orchestrator.chat(engine, uid, request)
                ms = (perf_counter_ns() - start) / 1e6
            sessions[case["id"]] = (uid, reply.conversation_id)
            with engine.begin() as conn:
                entries = store.history(conn, reply.conversation_id)
            receipts = [
                r for e in entries if e.turn_id == request.turn_id for r in e.receipts
            ]
            tools = [r.name for r in receipts]
            evidence = orchestrator.search_evidence(
                orchestrator.completed_receipts(entries)
            )
            ids = list(reply.internship_ids)
            relevant = {stable_id(key) for key in case["relevant"]}
            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "tools": tools,
                    "tool_ok": tools == case["expected_tools"]
                    and all(r.status == "ok" for r in receipts),
                    "schema_ok": bool(drafts) and all(map(wire_schema, drafts)),
                    "expected_outcome": case["expected_outcome"],
                    "outcome": reply.outcome,
                    "outcome_ok": reply.outcome == case["expected_outcome"],
                    "ids": list(map(str, ids)),
                    "verified_ids": sorted(map(str, evidence)),
                    "grounded": sum(i in evidence for i in ids),
                    "relevant": sum(i in relevant for i in ids),
                    "ms": ms,
                    "retrieval": ir,
                }
            )
    return results


def summarize(rows):
    scores = {
        name: 100 * mean(row[field] for row in rows)
        for name, field in [
            ("Tool selection", "tool_ok"),
            ("Structured output", "schema_ok"),
            ("Expected outcome", "outcome_ok"),
        ]
    }
    count = sum(len(r["ids"]) for r in rows)
    grounded = sum(r["grounded"] for r in rows)
    scores["Grounded recommendations"] = 100 * grounded / count if count else None
    scores["Hallucinated recommendations"] = (
        100 * (count - grounded) / count if count else None
    )
    scores["Relevant recommendations"] = (
        100 * sum(r["relevant"] for r in rows) / count if count else None
    )
    retrieval = {}
    for method in QUERIES:
        runs = [r["retrieval"][method] for r in rows if r["retrieval"]]
        retrieval[method] = dict(
            n=len(runs),
            recall=mean(r["recall"] for r in runs),
            mrr=mean(r["rr"] for r in runs),
            **latency([r["ms"] for r in runs]),
        )
    return {
        "scores": scores,
        "turns": len(rows),
        "recommended": count,
        "grounded": grounded,
        "chat_latency": latency([r["ms"] for r in rows]),
        "retrieval": retrieval,
    }


def markdown(report):
    s = report["summary"]
    lines = [
        f"### Internship finder benchmark · {report['mode']}",
        "",
        f"{s['turns']} golden turns · {report['listings']} listings · {s['recommended']} recommended IDs",
        "",
        "| Agent metric | Result |",
        "|---|---:|",
    ]
    for name, value in s["scores"].items():
        lines.append(
            f"| {name} | {value:.2f}% |" if value is not None else f"| {name} | N/A |"
        )
    lines += [
        "",
        "| Retrieval | Queries | Recall@10 | MRR@10 | p50 ms | p95 ms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method, r in s["retrieval"].items():
        lines.append(
            f"| {method} | {r['n']} | {r['recall']:.4f} | {r['mrr']:.4f} | {r['p50_ms']:.2f} | {r['p95_ms']:.2f} |"
        )
    t = s["chat_latency"]
    return "\n".join(
        [
            *lines,
            "",
            f"Chat latency p50 {t['p50_ms']:.2f} ms · p95 {t['p95_ms']:.2f} ms.",
            "",
            "Synthetic catalogue and fixed offline embeddings. Latency is measured per run.",
            "",
        ]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline",
        dest="live",
        action="store_false",
        help="Run the reference policy and fixed embeddings without API calls (default)",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Call the configured OpenAI model (billable)",
    )
    parser.set_defaults(live=False)
    parser.add_argument("--out", type=Path, default=HERE / "reports")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare deterministic quality scores to baseline",
    )
    args = parser.parse_args()
    if args.check and args.live:
        parser.error("--check is for the deterministic offline baseline")
    cases = read_cases()
    with database() as engine:
        with engine.begin() as conn:
            pg, vector = conn.exec_driver_sql(
                "SELECT version(), extversion FROM pg_extension WHERE extname='vector'"
            ).one()
        rows = evaluate(engine, cases, args.live)
    summary = summarize(rows)
    report = {
        "mode": MODEL if args.live else "offline rule-based model",
        "postgres": pg,
        "pgvector": vector,
        "listings": len(ROLES) * 4,
        "dataset_sha256": hashlib.sha256(
            GOLD.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        "summary": summary,
        "cases": rows,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    md = markdown(report)
    (args.out / "benchmark.md").write_text(md, encoding="utf8")
    (args.out / "benchmark.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    print(md)
    if args.check:
        baseline = json.loads((HERE / "baseline.json").read_text())
        quality = {
            "scores": summary["scores"],
            "recommended": summary["recommended"],
            "retrieval": {
                k: {m: v[m] for m in ["n", "recall", "mrr"]}
                for k, v in summary["retrieval"].items()
            },
        }
        if quality != baseline:
            raise SystemExit(
                "Offline quality changed; inspect per-query results before updating baseline."
            )


if __name__ == "__main__":
    main()
