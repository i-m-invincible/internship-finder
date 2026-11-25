# Internship Finder

**[Open the live Guest Demo](https://internship-finder-guest-demo.alkalioasis.chatgpt.site/)**

![Next.js Command Deck showing sample internship matches, resume import, and the tool trace](docs/images/command-deck.jpg)

B.Tech students can describe a software or AI internship, narrow results in a follow-up, and save a shortlist. The no-login demo uses a fictional catalogue.

## Architecture

```mermaid
flowchart LR
    I["Scheduled ingestion<br/>Public internship feeds"]
    P[("PostgreSQL 17 + pgvector<br/>FTS and vector search fused with RRF")]
    A["FastAPI tool loop<br/>gpt-6.2-sol in model-backed mode"]
    U["Next.js Command Deck<br/>Chat, resume import, and shortlist"]

    I -->|Normalize and upsert| P
    P <-->|Search, preferences, and verified receipts| A
    A <-->|Same-origin API| U
```

The free deployment uses the same validation and conversation store with local tool selection and PostgreSQL full-text search. The backend verifies each recommended listing ID against successful search results before returning its card. See the [architecture and tool contracts](docs/ARCHITECTURE.md).

## Eval benchmark

The published offline benchmark uses 40 synthetic listings, fixed embeddings, and 50 golden turns executed with the reference tool policy. The retrieval scores cover the 34 queries with at least one relevant listing.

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
| Hallucinated recommendation IDs | 0/96 (0%) |
| Relevant recommendations | 70/96 (72.92%) |

These are fixture results. The [evaluation guide](evals/README.md) defines the metrics, and GitHub Actions publishes the per-query results and generated tables.

## Run locally

With Docker Compose v2, run these three commands from the repository root.

```sh
docker compose up --build --wait
docker compose exec web python -m app.worker.ingest --offline
curl --fail http://localhost:8000/api/health
```

Open [localhost:8000](http://localhost:8000) for the Command Deck. Compose starts PostgreSQL 17 with pgvector, applies migrations, and serves the Next.js export and FastAPI together. The seed supplies two fictional listings. In Windows PowerShell use `curl.exe` for the health check.

## Deploy for students

Use the Free Render Blueprint with a Free Supabase or Neon PostgreSQL project. The [deployment guide](docs/DEPLOYMENT.md) also covers Railway Free and an optional Vercel Hobby frontend. See [`.env.example`](.env.example) for settings and [the evaluation guide](evals/README.md) for the offline command.
