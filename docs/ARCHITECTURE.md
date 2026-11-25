# Conversational Internship Finder

An Indian B.Tech student can describe a role, refine a stipend or location constraint in a later turn, and save preferences for future searches. A single Python backend owns the authenticated session, tool dispatch, retrieval and rendering. PostgreSQL 17 with pgvector holds the catalogue and conversation history. The model interprets requests and selects from retrieved listings. The backend supplies every displayed employer, stipend and application link.

## Contract files

```text
docs/ARCHITECTURE.md
backend/app/
  contracts.py                         # Tool arguments, results, Responses schemas and evidence check
  db/
    models.py                          # SQLAlchemy 2.0 declarative metadata
    0001_schema.sql                    # Immutable baseline, executable on a fresh database
    hybrid_search.sql                  # One bound statement per search
    alembic.ini
    migrations/
      env.py                           # Online and offline Alembic entry point
      versions/0001_initial.py          # Applies the frozen SQL and defines rollback
```

Target Python 3.12+, Pydantic 2, SQLAlchemy 2.0, Alembic 1.x, psycopg 3, the Python pgvector adapter and the PostgreSQL pgvector extension 0.8+. From the repository root, supply a `postgresql+psycopg://...` URL through `DATABASE_URL` and run `python -m alembic -c backend/app/db/alembic.ini upgrade head`. Append `--sql` to inspect the DDL offline. The database needs the vector extension files installed and a migration role allowed to enable it. Use a separate application role with table access. The standalone SQL is also a fresh-database fixture. Use Alembic for a version-tracked deployment. Future revisions preserve the baseline file. Downgrading to base deletes the six application tables and preserves the shared extension.

## Catalogue and student data

| Relation | Identity and write contract |
| --- | --- |
| internships | Stable UUID per source and external ID. Upsert on this pair. Two sources can advertise the same job under different IDs. |
| users | Map a verified identity-provider subject, qualified by issuer, to an internal UUID. |
| user_preferences | One optional row per user. Arrays hold normalized keys. A missing row means empty preferences. |
| conversations | One owner per conversation. Check ownership on every read and write. |
| messages | Append ordered user, tool and assistant messages. A turn UUID groups them. The unique conversation/sequence pair defines replay order. |
| user_interactions | Append view, click, save or dismiss events. The history index supports existence checks per student and listing. |

Normalize skills and city keys at ingestion and query time using the same trimming, lowercase and alias map (for example, Bangalore → Bengaluru). Preserve title and company display text. Record integer INR per month, treating an explicit unpaid stipend as zero and an undisclosed stipend as null. Leave unknown modes, dates and durations null. Only ingest a duration in months when the source supports the conversion. Validate HTTP(S) application URLs and store timezone-aware timestamps.

Hash a canonical UTF-8 serialization of normalized listing fields with SHA-256, excluding derived vectors and write timestamps. A source refresh updates changed fields, activity and `updated_at` explicitly in the upsert. Repeated identical observations are a no-op. Deactivate confirmed withdrawals. Search enforces expiry even between refreshes. Clear the embedding when its input changes. Embed the title, skills and description with one versioned model producing 1,536 finite values and a nonzero norm. Write back only if the content hash still matches. Rebuild the vector corpus before switching embedding spaces.

## Search and ranking

Execute `db/hybrid_search.sql` using SQLAlchemy `text()` and a bind dictionary. The SQL file is the executable ranking contract. Bind the six validated search arguments plus the authenticated `user_id` and server-generated `query_embedding`. Pass the embedding as a validated pgvector text value or null, the lists as PostgreSQL text arrays, and the limit as an integer from 1 through 20. Apply any user-requested follow-up changes to the preceding search's effective filters before dispatch. Use saved mode, locations and stipend as initial defaults when the student has not overridden or cleared them. Target roles can supply query text for a profile-based search. Saved skills contribute a soft boost.

1. Filter active, unexpired listings. A requested minimum must be met by the known lower stipend bound. Locations match any requested city and skills match any explicitly requested skill. Empty lists and null scalar filters impose no restriction. A student's prior dismissal excludes that listing from both branches.
2. The lexical branch takes up to 100 matches using weighted cover-density rank. English stemming covers title and description. Simple lexemes preserve employer and skill names. The query searches both configurations. The stored search vector and its GIN index avoid rebuilding tokens per listing.
3. The vector branch takes up to 100 nearest embeddings. For cosine distance `d`, similarity is `1 - d`, so ascending `<=>` gives descending similarity and permits a cosine HNSW index scan. Null query vectors disable this branch. Missing listing embeddings still permit lexical hits. With selective filters, use `SET LOCAL hnsw.iterative_scan = strict_order` inside the search transaction and inspect recall against exact scans. ANN candidate membership can vary at the cutoff. The database planner may choose an exact scan on small sets. [pgvector querying and indexing](https://github.com/pgvector/pgvector)
4. Rank each branch independently from 1. Sum `1 / (60 + rank)` across branches containing the ID. A first-place single-branch hit earns approximately 0.01639. Add 0.001 per distinct saved skill match, capped at 0.003, and 0.002 once for any previous click on this listing. Repeated clicks cannot amplify the score. Views and saves remain available as history. Sort by score descending, then UUID ascending. Given the same candidate sets and database snapshot the order is deterministic.

## Tool boundary

Send `model=MODEL` (configured as `gpt-6.2-sol`) and `tools=responses_tools()` to the Responses API. Validate each function call's raw JSON with its registered argument model's `model_validate_json`. Return the validated result as a `function_call_output` with the corresponding `call_id`. Preserve response items required for continuation. Request the final object with `text={"format": response_text_format()}`. All object keys are required, unknown keys fail validation, and nullable fields express absence. [Responses function calling](https://developers.openai.com/api/docs/guides/function-calling) · [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

| Tool | Inputs and success result | Dispatcher rule |
| --- | --- | --- |
| parse_resume_profile | Resume text → skills, graduation year or null, target roles | Extract only supported facts. Use empty lists for unknown skills or roles. Require student intent before persisting preferences. |
| search_internships | Query, stipend floor, mode, locations, skills, limit → ordered listing snapshots with UUIDs and scores | Supply identity and embeddings server-side. An empty result is a successful search. |
| save_user_preference | User UUID and typed patch → applied acknowledgement | Match authenticated user. Upsert just the non-null fields atomically. Empty arrays clear lists. Null skips a field, including scalar fields. |
| record_feedback | User UUID, listing UUID and event → applied acknowledgement | Match authenticated user, validate the event against the observed or explicitly requested action, and check the listing was exposed to this student. |

Treat resume and listing text as data throughout tool dispatch. Bound request size and model/tool iterations. Never save raw resume text to messages, tool receipts or logs. When a resume is pasted, persist a redacted user message and retain only the consented summary or extracted preferences. A tool error produces a typed dispatcher failure (invalid arguments, forbidden, unavailable or timeout). Only successful outputs enter the evidence set. Retry transient reads with a bounded deadline.

## Memory, retries and verified recommendations

1. Resolve the student and conversation from the authenticated request. Assign a stable client request/turn UUID for retries. Serialize turns per conversation, for example with a session advisory lock released in a finally block. Use short write transactions and never hold a write transaction open across model calls. Under the lock, replay a completed turn on retry or resume from its persisted messages.
2. The dispatcher writes tool receipts to server-authored tool messages. Each entry in `tool_calls_json` has a call ID, tool name, redacted arguments, status and validated output. Pair each mutation and its success receipt in one transaction. On replay, reuse the stored receipt for that call. Persist pending calls before dispatch so retries recover the original call IDs. The assistant's final message marks the turn complete.
3. Build a `frozenset[UUID]` from successful server-authored search outputs in the current turn and completed prior turns belonging to this user and conversation. Read ordered durable messages even if the model sees a shorter summary. User text, assistant statements, failed tools, and other conversations supply no evidence. Check current activity, expiry and dismissals again before rendering earlier hits.
4. Pass the completed model output and the resulting set to `validate_turn(payload, verified_ids)`. JSON Schema constrains structure. Pydantic validation context enforces membership and rejects duplicates, missing evidence and inconsistent outcomes. The final wire object contains only a controlled outcome and ordered IDs. The renderer maps outcome codes to conversational copy, asks for clarification when appropriate and builds cards from verified records, preserving order. This closes the free-text path for invented listings. [Pydantic validation context](https://docs.pydantic.dev/latest/concepts/validators/#validation-context)
5. For a refusal, incomplete response, stale listing or validation failure, withhold the draft. Retry once with refreshed evidence or return a server-generated clarification or availability message. Confirm mutation outcomes only against successful receipts. Render a parsed profile from the validated parse result when requested.

## Acceptance checks

Apply the migration to a disposable PostgreSQL 17 database and inspect generated columns, constraints and index operator classes. Compare ORM DDL with the baseline on subsequent schema changes. Seed lexical-only, vector-only and dual hits, repeated clicks, a second user, a dismissed hit, an expired hit and an unknown stipend. Check branch ranks, bounded boosts, strict filters and deterministic final tie order. Use representative catalogue sizes and `EXPLAIN (ANALYZE, BUFFERS)` to assess latency and plans before setting a search SLO.

Exercise the JSON boundary with missing keys, extra keys, numeric strings, oversized lists, malformed UUIDs and fabricated IDs. Include a follow-up referencing a genuine prior hit, an ID copied from another conversation, an empty evidence set and a retried feedback call. Track search latency, zero-result rate, embedding fallback, validation failures and tool retries. Log request IDs and timings without resume bodies or preference content.

## Running the backend

From `backend/`, run `uv sync`, apply the baseline with `uv run python -m alembic -c app/db/alembic.ini upgrade head`, and start the API with `uv run uvicorn app.main:app`. Set `DATABASE_URL` for Postgres. Browser sessions need `FREE_LAUNCH=1` and `BROWSER_SESSION_SECRET`. Model-backed operation uses `OPENAI_API_KEY` for Responses and embeddings, and `AUTH_ISSUER`, `AUTH_AUDIENCE`, and `AUTH_JWKS_URL` for RS256 bearer tokens on authenticated routes.

Run `uv run python -m app.worker.ingest` for one refresh, append `--schedule` to refresh immediately and every six hours, or use `--offline` to load the local lexical seed. Use a disposable database for the seed.

`POST /api/chat` requires `message` and a client-generated `turn_id` UUID. Omit `conversation_id` on the first turn. Keep the returned conversation ID for follow-ups and reuse the same turn ID when retrying a request. The API stores ordered messages with redacted user text, typed tool receipts, and verified replies. Use `resume_text` for a resume attachment. A `preference_patch`, `save_resume_profile`, or `feedback` field authorizes the corresponding chat mutation for that turn.

`POST /api/resume/parse` accepts `resume_text` and returns an extracted profile. `GET /api/internships/search` accepts the search fields in the tool contract, with repeated `locations` and `skills` query parameters, a default limit of 10, and an optional `use_saved_preferences=false`. `POST /api/interactions` accepts `internship_id` and `event_type` for a listing already shown to the authenticated student. The API serves the full request and response schemas at `/docs`.

Run `uv run ruff check .`, `uv run mypy app`, and `uv run pytest -q` from `backend/`. The tests use a temporary bundled PostgreSQL and pgvector cluster by default. Set `TEST_DATABASE_URL` to run against a PostgreSQL 17 server with pgvector installed and a role allowed to create a disposable test database and enable the extension. Tests mock Responses calls and do not require an OpenAI or identity-provider account.

## Web launch

The Next.js App Router and TypeScript Command Deck builds to a static export in `frontend/out/`. FastAPI serves it on the API origin in Docker. A Vercel deployment serves the same export and rewrites `/api/*` to FastAPI. The API allows one configured HTTPS frontend origin for proxied browser mutations and marks API responses `no-store`. The classic workspace remains available at `/classic/`. `GET /api/config` exposes the Supabase project URL and publishable key when student sign-in is configured. `GET /api/internships/saved` returns the authenticated student's latest 20 active saved listings. Chat cards include reasons derived from verified listing fields, the effective search filters, and saved skill overlap. Guest Demo uses a separate fictional catalogue in the browser. See the [deployment guide](DEPLOYMENT.md).

With `FREE_LAUNCH=1`, a signed HttpOnly cookie identifies the student and the built-in policy chooses tools and extracts explicit resume facts. The same tool contracts, durable receipts, shortlist ownership checks, and verified card renderer apply. The ranking SQL uses its lexical branch while query embeddings are disabled. See [deployment](DEPLOYMENT.md) for the free Render setup.
