# Deploy the student workspace for free

The Blueprint creates one **Free** Render web service for React and FastAPI. The free workspace uses signed browser sessions and PostgreSQL keyword matching. The Docker process applies Alembic at startup, then refreshes the catalogue on startup and every six hours while the web service is awake. [Render Free services](https://render.com/docs/free)

## PostgreSQL

Use a separate database or project for this app. Choose PostgreSQL 17 with pgvector 0.8+. Keep one stable database session per chat connection because the orchestrator uses session advisory locks. Use the direct endpoint on Neon. On Supabase use the direct endpoint if the deployment has IPv6 connectivity, or the session pooler on port 5432 if the deployment needs IPv4. [Neon pgvector](https://neon.com/docs/extensions/pgvector) · [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres)

1. Create a dedicated Supabase project in a **Free** organization with the Data API disabled. Supabase **Connect → Session pooler** gives the IPv4 connection on port 5432. For Neon, use a dedicated Free database with a direct connection. [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Neon pgvector](https://neon.com/docs/extensions/pgvector)

2. In the Render Blueprint setup, enter `DATABASE_URL` using the connection shown by the database provider. Change the scheme to `postgresql+psycopg://`, percent-encode the database password in the URL, and add `sslmode=require` as shown below. Paste the complete value into Render's secret field.

   ```text
   postgresql+psycopg://postgres.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
   ```

   The startup connection must be able to create the `vector` extension and run migrations. A dedicated project isolates the database for this pilot. To use a separate runtime login, grant it table access and provide the migration login in `MIGRATION_DATABASE_URL`. [Supabase pgvector](https://supabase.com/docs/guides/database/extensions/pgvector)

## Render launch

1. Push the project to a Git repository you control. Connect that repository to Render and create a Blueprint using the root `render.yaml`. The Blueprint selects Free and generates the browser session signing secret. A workspace without a payment method stays within the included usage limits. [Render Blueprint](https://render.com/docs/blueprint-spec) · [Render Free limits](https://render.com/docs/free)
2. Set `DATABASE_URL` in the dashboard. Wait for `/api/health` to return `{"status":"ok"}`, then look for the ingestion job in the service logs.
3. Open the deployed URL and select **Live search**. Start with a query such as “Find internships,” then verify a listing's Apply link, Save, Dismiss, and a follow-up filter. The shortlist is tied to the current browser session, which expires after 30 days.

Render can sleep after 15 minutes of inactivity. The first visit after sleep can take about a minute. Supabase Free can pause a database project after a week of low activity. [Render Free services](https://render.com/docs/free) · [Supabase project pausing](https://supabase.com/docs/guides/platform/free-project-pausing)

For an optional deployment with email-link sign-in and model access, set `FREE_LAUNCH=0`. Configure `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `AUTH_ISSUER`, `AUTH_AUDIENCE`, and `AUTH_JWKS_URL` for Supabase Auth with RS256 and add the URL to its allowed redirects. `OPENAI_API_KEY` enables metered model and embedding requests in that mode. [Supabase auth signing keys](https://supabase.com/docs/guides/auth/signing-keys)

Only verified live recommendations have an external Apply link. The publicly shared Guest Demo uses sample listings and keeps its session in the browser. For real resumes, the browser extracts PDF text before sending the text to the API. Scanned PDFs require a separate text conversion.
