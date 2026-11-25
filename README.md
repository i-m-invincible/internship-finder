# Internship Finder

**[Open the live Guest Demo](https://internship-finder-guest-demo.alkalioasis.chatgpt.site/)** to try a conversation, upload a sample resume, or build a shortlist without an account.

B.Tech students can search for software and AI internships, refine a search in a follow-up, and save verified listings. Guest Demo uses fictional roles. The free student workspace uses a browser session, keyword matching, and the live catalogue.

## Architecture

```mermaid
flowchart LR
    B["Browser · React and TypeScript"]
    D["Guest Demo · sample catalogue"]
    F["FastAPI · conversation and tool dispatch"]
    M["OpenAI Responses · optional mode"]
    P[("PostgreSQL 17 · pgvector and FTS")]
    W["Scheduled ingestion · public job feeds"]

    B --> D
    B -->|browser session, chat and listing actions| F
    F <-->|strict tool schemas and outputs| M
    F <-->|hybrid RRF, preferences and verified receipts| P
    W -->|normalized listings and embeddings| P
```

See the [Phase 1 architecture](docs/ARCHITECTURE.md) for the ranking SQL, tool contracts, and grounding rules.

## Eval benchmark

The reproducible offline run uses 40 synthetic listings, fixed embeddings, 50 golden chat turns, and a rule-based Responses double. Retrieval metrics cover the 34 queries with at least one relevant listing.

| Retrieval | Recall@10 | MRR@10 |
| --- | ---: | ---: |
| FTS | 0.5980 | 0.8824 |
| Vector | 0.8897 | 0.9706 |
| Hybrid RRF + personalization | 1.0000 | 1.0000 |

| Agent check | Result |
| --- | ---: |
| Tool selection accuracy | 50/50 (100%) |
| Structured output accuracy | 50/50 (100%) |
| Expected outcome accuracy | 50/50 (100%) |
| Grounded recommendations | 96/96 (100%) |
| Relevant recommendations | 70/96 (72.92%) |

These scores measure the offline fixture and reference policy. The [evaluation guide](evals/README.md) defines the metrics and documents a separate hosted-model run. CI publishes the generated Markdown and JSON reports as artifacts.

## Local setup

With Docker and Compose v2, run the following from the repository root. Guest Demo needs no credentials.

```sh
docker compose up --build --wait
docker compose ps
curl --fail http://localhost:8000/api/health
```

Open [http://localhost:8000](http://localhost:8000). Compose starts PostgreSQL 17 with pgvector, applies Alembic migrations, and serves React and FastAPI on the same origin. Select **Live search** for the database-backed workspace.

If port 8000 is occupied, set `WEB_PORT` in `.env` and use that port in the browser and health check.

To refresh the local catalogue from public internship feeds, start the ingestion profile. The default local configuration uses keyword search and ingestion without embeddings.

```sh
docker compose --profile ingest up --build -d
docker compose logs -f worker
```

Load the deterministic lexical seed into the local database for a repeatable test.

```sh
docker compose run --rm web python -m app.worker.ingest --offline
```

For hot reload, leave the Compose API running and start Vite. Open the URL it prints.

```sh
cd frontend
npm ci
npm run dev
```

```sh
# From the repository root
uv run --project backend --locked --python 3.14.6 python evals/run_evals.py --check
cd backend
uv sync --locked --python 3.14.6
uv run --locked ruff check .
uv run --locked mypy app
uv run --locked pytest -q
```

## Deploy the student workspace

The [deployment guide](docs/DEPLOYMENT.md) walks through the free Render Blueprint, Neon or Supabase Postgres, browser sessions, and the first ingestion run.
