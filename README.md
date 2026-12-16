# Internship Finder | Fictional portfolio demo

This branch runs a read-only FastAPI host for the Next.js VectorDeck workspace. Five fictional internships and a sample student let you try a search without an account. Role descriptions are examples. No applications are accepted. No employer feed, database, model key, analytics or background job is needed.

[Open the Render deployment form](https://render.com/deploy?repo=https://github.com/i-m-invincible/internship-finder/tree/codex/m10-portfolio) · [Render branch selection](https://render.com/docs/deploy-to-render)

Use the repository owner's authorized Render Hobby workspace. Allow the GitHub integration to read this private repository. Verify the Blueprint branch is `codex/m10-portfolio`, the plan is Free and exactly one web service appears. Stop if asked to pay. No service URL is claimed here.

## Three-minute walkthrough

1. Start with the remote Python search. Read the matching skills and the eligibility caveat. Salary, location and shortlist controls use fictional examples.
2. Save Python Engineering Intern. Open Shortlist, dismiss the card and return to Workspace. Refine with **Only in Pune**. The latest group contains one role.
3. On mobile, open **Your profile**. Select **Review sample profile**. On the earlier preview these controls are called Operator profile and Import resume. Select **Use fictional student profile**, parse it and review the draft. Use **Reset demo** to clear this tab. Avoid entering personal details.

The full research application separately evaluates employer clauses, eligibility, skill relationships and hypothetical plans. Those engines are outside this browser example. Its sample search runs in memory and its displayed timings measure local interactions.

## Local preview

Build with `docker build --build-arg NEXT_PUBLIC_DEMO_ONLY=true -t internship-preview .` then run `docker run --rm -p 127.0.0.1:8000:8000 -e NEXT_PUBLIC_DEMO_ONLY=true internship-preview`. Open http://127.0.0.1:8000/ and verify /api/health returns status ok and catalogue fictional. All write requests are rejected. A mode mismatch stops startup. This branch deliberately excludes student APIs, employer evidence, research reports and GitHub workflows. Use the full development checkout for those workflows.

Render Free may sleep after 15 minutes. Allow about a minute for the first page. If the screen stays blank, check the service build, environment flag and health endpoint. Roll back only to another verified fictional build or suspend the service.
