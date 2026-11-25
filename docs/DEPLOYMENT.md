# Deploy Internship Finder on free tiers

Start with one Render Free web service and one Free Neon or Supabase database. The Docker image serves the Next.js Command Deck and FastAPI from the same origin. Railway Free can run the same image. Vercel Hobby can serve the Next.js export separately for a personal, noncommercial project. [Render Free services](https://render.com/docs/free) · [Railway Free plan](https://docs.railway.com/pricing/free-plan) · [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)

The free deployment runs local tool selection and PostgreSQL full-text search. It needs a database URL and a signing secret. The live catalogue refreshes from public feeds on startup and every six hours while the server is running. The scheduled refresh runs inside the web service.

## 1. Set up PostgreSQL

Use a dedicated Free project with PostgreSQL 17 and pgvector 0.8 or later. The startup migration creates the `vector` extension if needed and applies the schema. Use the database owner's connection for this migration, or supply a migration-only connection as `MIGRATION_DATABASE_URL` and grant the runtime role access to the application tables. [Neon pgvector](https://neon.com/docs/extensions/pgvector) · [Supabase pgvector](https://supabase.com/docs/guides/database/extensions/pgvector)

| Provider | Connection to use |
| --- | --- |
| Neon Free | Open **Connect**, turn connection pooling off, and copy the direct URI. |
| Supabase Free | Disable Data API when creating this direct-database project. Open **Connect** and select **Session pooler** on port `5432` for IPv4. The direct endpoint also works when your host has IPv6. |

The application keeps a PostgreSQL session advisory lock during a chat turn, so the connection needs session affinity. Keep the connection TLS options from the provider, and use the `postgresql+psycopg://` scheme. Percent-encode the password if you assemble the URI yourself. [Neon connection guide](https://neon.com/docs/connect/connect-from-any-app) · [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres)

```text
# Neon direct
postgresql+psycopg://ROLE:ENCODED_PASSWORD@DIRECT_HOST/DB?sslmode=require

# Supabase session pooler
postgresql+psycopg://postgres.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
```

Set the complete URI in the API host's private `DATABASE_URL` setting. Keep it on the backend alongside `BROWSER_SESSION_SECRET`. See [`.env.example`](../.env.example) for each setting.

## 2. Deploy FastAPI

### Render Free

1. In Render, choose **New → Blueprint** and connect the repository and branch to deploy. Keep the Blueprint path at the default `render.yaml`. It declares one Free Docker web service, sets the startup flags, and generates the signing secret. [Render Blueprints](https://render.com/docs/infrastructure-as-code)
2. Enter `DATABASE_URL` and deploy the Blueprint. The Docker image applies the migrations before starting FastAPI. Render assigns a public URL and checks `/api/health`.
3. Open the assigned URL to use the bundled Next.js app. If you want the frontend on Vercel, continue to step 3 below.

Render Free can sleep after 15 minutes without incoming requests. The first visit after sleep can take about a minute. A Supabase Free project can pause after a week of low activity. [Render Free services](https://render.com/docs/free) · [Supabase project pausing](https://supabase.com/docs/guides/platform/free-project-pausing)

### Railway Free

1. Create one service named `internship-finder` from the GitHub repository in a **Free** Railway workspace. Keep the repository root and the default Dockerfile. Railway supplies `PORT`, and the image uses its built-in start command. [Railway Dockerfiles](https://docs.railway.com/builds/dockerfiles) · [Railway Free plan](https://docs.railway.com/pricing/free-plan)
2. Set `DATABASE_URL` and a unique `BROWSER_SESSION_SECRET` of at least 32 bytes in the service's Variables tab. Generate a secret locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
3. Set `FREE_LAUNCH=1`, `MIGRATE_ON_START=1`, `AUTO_INGEST=1`, and `WEB_CONCURRENCY=1`. Set the healthcheck path to `/api/health` and timeout to 120 seconds. The [Railway configuration](../.railway/railway.ts) declares these settings and the database pool sizes. If you use the CLI, run `railway link`, `railway config plan`, then `railway config apply` after reviewing that it targets this service. The DB and signing secret stay in the dashboard. [Railway Infrastructure as Code](https://docs.railway.com/infrastructure-as-code)
4. In the service settings, choose **Networking → Generate Domain** for its public URL. [Railway domains](https://docs.railway.com/networking/domains/working-with-domains)

Railway Free includes $1 of resource usage per month and stops services when that allowance runs out. Ingestion and open database connections can extend the time a service stays awake. Render Free is the recommended starting point for the student pilot. [Railway Free limits](https://docs.railway.com/pricing/free-plan)

## 3. Serve the Next.js frontend on Vercel

Skip this step when using the UI bundled with FastAPI.

1. Import the same repository and select `frontend` as the Root Directory. Use Node.js 24 and the personal **Hobby** plan. [Vercel build settings](https://vercel.com/docs/builds/configure-a-build) · [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)
2. Set Vercel's `FASTAPI_ORIGIN` to your API's HTTPS origin, such as `https://your-api.onrender.com`. Leave `NEXT_PUBLIC_DEMO_ONLY` unset. The [Vercel config](../frontend/vercel.mjs) builds the static `out/` directory and proxies `/api/*` through the frontend's own origin with caching disabled. [Vercel programmatic config](https://vercel.com/docs/project-configuration/vercel-ts) · [Vercel external rewrites](https://vercel.com/docs/routing/rewrites)
3. Set `FRONTEND_ORIGIN` on **FastAPI** to the exact production Vercel origin, such as `https://your-site.vercel.app`. In Render, add it in the web service Environment tab. In Railway, add it as a service variable. Redeploy the API after adding it. Guests use host-only cookies on the UI origin. A separate preview hostname needs its own deployment configured for that origin.

## Verify the public launch

1. Open `/api/health` on the public UI host. A successful response is `{"status":"ok"}`. For a split deployment this also verifies the Vercel rewrite.
2. Check the API logs for the startup ingestion run. Open the Command Deck, submit “Find internships”, and check the session indicator. Try a follow-up, Save, Dismiss, and the shortlist. Open an independent browser session to confirm it starts with a separate shortlist.
3. Share the verified URL. The first set of live results depends on current feeds and your filters. The local seed is for development, and the hosted Guest Demo uses its own fictional catalogue.

## Local development

The three Compose commands in the [README](../README.md) load the local seed. To fetch public postings periodically in the local stack, run `docker compose --profile ingest up --build -d`. To inspect the worker, run `docker compose logs -f worker`. Use `WEB_PORT` in `.env` if port 8000 is in use.

For hot reload, leave Compose running and run `npm ci` and `npm run dev` from `frontend/`. Open `http://127.0.0.1:3000`. Its development proxy defaults to the API on `http://127.0.0.1:8000`. Set `FASTAPI_ORIGIN` in the development shell if the API listens elsewhere.

The optional model-backed mode uses `FREE_LAUNCH=0`, `OPENAI_API_KEY` and the RS256 issuer, audience and JWKS settings in [`.env.example`](../.env.example). It uses metered requests. With Supabase Auth, configure the frontend's `/classic/` URL as an allowed redirect for the email-link flow. [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys)
