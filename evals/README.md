# Internship finder evaluation

Run from the repository root with uv. The first run downloads the locked backend development environment, including PostgreSQL and pgvector. Each invocation creates, seeds and removes a private local cluster. It ignores the application's database URL and requires a runner that can start a local process and connect to it. CI uses Ubuntu and Python 3.14.

```sh
uv run --project backend --locked --python 3.14 python evals/run_evals.py --offline --check
```

Copy `evals/reports/benchmark.md` into a README. The companion `benchmark.json` includes engine versions, the golden-file digest, per-query tool sequences, outcomes, recommendation IDs, verified IDs, ranked lists and timings. Use `--out PATH` for another directory. GitHub Actions runs the offline check on pushes and pull requests and publishes both files as artifacts. A changed quality baseline exits nonzero after writing the reports. Review changed results against the golden labels before editing `baseline.json`.

## What the two modes measure

**Offline** runs the production chat orchestrator, dispatcher, Pydantic contracts, conversation store and search SQL. A small rule-based Responses double reads the same message, saved profile, previous effective filters and tool outputs as the hosted model. Its parser uses literal resume facts. Neither double receives gold labels. Offline agent scores describe this reference policy on these fixtures.

**Live** calls the application's configured Responses model for tool selection, resume parsing and final output. Set `OPENAI_API_KEY` and run the command below when you want a hosted-model measurement. This incurs API charges. The catalogue, embeddings, search configuration and relevance labels stay fixed so changes in agent results can be inspected separately. Live generations and elapsed times can vary.

```sh
uv run --project backend --locked --python 3.14.6 python evals/run_evals.py --live --out evals/reports/live
```

## Corpus and judgments

The 50 scored turns include 10 explicit searches, 10 linked follow-ups, five clarifications, five saved-profile searches, 10 synthetic resume pastes, five out-of-domain requests and five impossible searches. A follow-up uses its parent's persisted conversation and user. Every other turn starts with a fresh student. Saved-profile cases include a prior click and a dismissal. Out-of-domain requests use the agent's existing `clarify_query` outcome. Impossible searches expect `no_matches`.

Each JSONL record includes an expected ordered tool sequence, expected outcome, canonical retrieval arguments and hand-labelled relevant listing keys. The Bengaluru-or-remote follow-up uses two searches because the tool combines city and mode with AND. The ablations merge their lists round-robin, deduplicate and truncate at ten. The chat path selects cards using the agent's own calls and arguments.

The catalogue contains ten role families and four listings per family, with stable UUIDv5 IDs derived from keys such as `api-b`. Variants include remote paid, onsite paid, hybrid paid, and remote unpaid placements. Four onsite listings await vector backfill. Document and query embeddings use fixed 1,536-dimensional hashed token counts plus a small role-synonym dictionary. These synthetic embeddings encode domain knowledge and make the benchmark suitable for retrieval regression testing. Production embedding quality and large-catalogue ANN recall require a separately judged corpus.

## Metric definitions

| Metric | Unit and denominator |
|---|---|
| Tool selection | Percentage of all 50 turns whose persisted tool names match the expected order and whose calls all succeeded. An expected empty tool sequence counts. |
| Structured output | Percentage of turns with at least one final model draft and all final drafts passing the strict Pydantic response shape, UUID, uniqueness and outcome checks. An invalid first draft followed by a repair still fails. |
| Expected outcome | Percentage of all turns whose delivered outcome equals the golden label. This also scores clarifications and empty searches. |
| Grounded recommendations | Total returned ID occurrences present in successful DB-backed search receipts for the same conversation through that turn, divided by all returned ID occurrences. Empty turns add zero to both counts. A run with zero recommendations reports N/A. |
| Hallucinated recommendations | Share of delivered recommendation IDs absent from the verified search receipts. A draft blocked by the grounding guard contributes no delivered IDs. A run with zero recommendations reports N/A. |
| Relevant recommendations | Fraction of returned ID occurrences judged relevant for the current turn. A real listing can be irrelevant after a preference changes. |
| Recall@10 | For each query with a nonempty gold set, distinct relevant hits in its first ten results divided by its total relevant listings. Report the unweighted mean over 34 queries. |
| MRR@10 | Mean reciprocal rank of the first relevant top-ten hit across the same 34 queries. A miss contributes zero. |
| Latency | Nearest-rank p50 and p95 in wall-clock milliseconds. Chat samples cover the complete orchestrator call on each of 50 turns. Retrieval samples cover argument validation, local query embedding, SQL execution and result merging per positive query. Cluster creation, seeding, metric calculation and report writes are outside the timed sections. |

The three retrievers receive identical golden filters, database eligibility rules and click/dismiss history. FTS orders by cover-density rank. Vector orders by pgvector cosine distance. Hybrid executes the application's RRF and preference/click boosts. Rank metrics isolate retrieval from query interpretation. The fixed synthetic corpus fits within the 100-candidate branch budgets. Timing uses one serial pass in fixed method order and reflects local cache and machine conditions. Only quality scores enter the reproducibility check.

## Reference run

Offline rule-based model, 40 synthetic listings, bundled PostgreSQL 18.6 and pgvector 0.8.6. The application schema targets PostgreSQL 17. The runner uses the database version pinned in the existing backend development lock.

| Retriever | Positive queries | Recall@10 | MRR@10 |
|---|---:|---:|---:|
| FTS | 34 | 0.5980 | 0.8824 |
| Vector | 34 | 0.8897 | 0.9706 |
| Hybrid + personalisation | 34 | 1.0000 | 1.0000 |

Across 50 turns, tool selection, structured output and expected outcome each passed 50/50. All 96 recommended IDs were grounded, zero were hallucinated, and 70/96 were relevant. The generated Markdown adds latency from your run.
