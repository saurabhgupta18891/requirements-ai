# Deployment Runbook

How to put RequirementsAI on the internet, in the order that avoids chicken-and-egg problems. The
host choices (Railway, Supabase, Cloudflare Pages) are the ones recommended in
[`DEPLOYMENT_OPTIONS.md`](DEPLOYMENT_OPTIONS.md).

Everything in the repo that this runbook relies on has been built and checked locally: the backend
image builds and runs, the database setup script works on an empty database, and the whole backend
test suite passes inside the production image. What has **not** been done yet is anything that needs
a real Clerk, Stripe, Railway, Supabase or Cloudflare account — those steps are marked **(needs account)**.

Third-party dashboards change their wording; the *what* below is stable, the exact menu names may not be.

---

## 1. Order of operations

1. **Supabase** — create the database, run the setup script. (Section 4)
2. **Clerk** — create the application; you need its keys before the backend can start with auth on. (Section 6)
3. **Railway** — deploy the backend with all variables set; note its public URL. (Section 5)
4. **Cloudflare Pages** — build the frontend against that URL. (Section 7)
5. **Clerk, again** — add the frontend's real URL as an allowed origin. (Section 6)
6. **Stripe** — products, webhook pointing at the backend URL, customer portal. (Section 8)
7. **Smoke test** — sign up, run, hit the limit, pay, export. (Section 9)
8. **Launch** — [`LAUNCH_CHECKLIST.md`](LAUNCH_CHECKLIST.md).

Do steps 1–9 in **test mode** (Clerk development instance, Stripe test mode) first, then repeat the
account-specific parts with live keys.

---

## 2. What runs where

| Piece | Host | Built from |
|---|---|---|
| API (FastAPI + LangGraph) | Railway | `backend/Dockerfile` (`backend/railway.json` configures it) |
| Database (PostgreSQL + pgvector) | Supabase | `backend/scripts/setup_db.py` |
| Frontend (static) | Cloudflare Pages | `frontend/` — `npm run build` → `dist/` |
| Login | Clerk | — |
| Payments | Stripe | — |
| LLM + embeddings | OpenAI | — |

The API is one container with one worker, started with `uvicorn app:app --host 0.0.0.0 --port $PORT`.
It writes logs to stdout only (`LOG_TO_FILE=false` is set in the image) and runs as a non-root user.
Its health check is `GET /` (returns `{"status":"ok"}`; does not touch the database).

---

## 3. Environment variables

### Backend (Railway → Variables)

Required for a public deployment:

| Variable | Value | Notes |
|---|---|---|
| `AUTH_ENABLED` | `true` | **Never deploy without it.** With it off, every visitor is one shared user with no limits. |
| `CLERK_ISSUER` | `https://<your-clerk-frontend-api>` | Clerk → API keys → "Frontend API URL". The server refuses to start without it when auth is on. |
| `CLERK_JWKS_URL` | `<issuer>/.well-known/jwks.json` | Same page / same host as the issuer. |
| `CLERK_AUTHORIZED_PARTIES` | `https://app.example.com` | The exact origin(s) of your frontend, comma-separated. Rejects tokens minted for other sites. |
| `CORS_ORIGINS` | `https://app.example.com` | Same origin(s). `*` works but is logged as a warning. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | from Supabase | See section 4 for which connection to use. Special characters in the password are fine. |
| `DB_SSLMODE` | `require` | Hosted databases need TLS. |
| `LITELLM_MASTER_KEY` | your OpenAI API key | The name is historical: when `LITELLM_BASE_URL` is empty the API calls OpenAI directly with this key. |
| `LLM_DEFAULT_MODEL`, `LLM_ALLOWED_MODELS` | e.g. `gpt-4.1` / `gpt-4.1,gpt-4o` | Only list models your key can use. |
| `STRIPE_SECRET_KEY` | `sk_test_…` / `sk_live_…` | |
| `STRIPE_WEBHOOK_SECRET` | `whsec_…` | From the webhook endpoint you create in section 8. |
| `STRIPE_PRICE_INDIVIDUAL` | `price_…` | The $29/month price. |
| `STRIPE_PRICE_TEAM` | `price_…` | The $99/month price. |
| `FRONTEND_URL` | `https://app.example.com` | Stripe sends people back here after paying or closing the portal. No trailing slash. |

Optional: `FREE_RUNS_PER_MONTH` (default 3), `LOG_LEVEL`, `DEDUP_SIMILARITY_THRESHOLD`,
`GUIDELINES_COMPLIANCE_THRESHOLD`. Railway provides `PORT` itself — do not set it.

At startup the API logs a `config | …` warning for every risky setting that is still left at its
development value (wildcard CORS, no authorized party, no LLM key, no TLS to the database, incomplete
Stripe settings, `FRONTEND_URL` on localhost). **A clean first log has none of them.**

### Frontend (Cloudflare Pages → Settings → Environment variables)

| Variable | Value |
|---|---|
| `VITE_CLERK_PUBLISHABLE_KEY` | `pk_test_…` / `pk_live_…` |
| `VITE_API_URL` | The Railway URL, e.g. `https://api.example.com` (no trailing slash) |

These are baked into the JavaScript **at build time**. After changing either, redeploy the frontend.
The publishable key is public by design; never put a secret key in a `VITE_` variable.

---

## 4. Database — Supabase **(needs account)**

1. Create a project; keep the database password somewhere safe.
2. Open the project's **Connect** panel and copy the connection details. Use the **Session pooler**
   (port 5432) — it works over IPv4 and keeps session-level behaviour, which LangGraph's checkpoint
   connections and the run-quota locks rely on. Do **not** use the Transaction pooler (port 6543).
   (The "direct connection" is IPv6-only on the free plan; use it only if your host supports IPv6.)
   With the pooler the user name looks like `postgres.<project-ref>`.
3. Put those values in the `DB_*` variables with `DB_SSLMODE=require`.
4. Create the tables from your machine (or any shell with the variables set):

   ```bash
   cd backend
   pip install -r requirements-prod.txt
   PYTHONPATH=src python scripts/setup_db.py          # create everything, then verify
   PYTHONPATH=src python scripts/setup_db.py --seed   # also embed the example corpus (needs LITELLM_MASTER_KEY)
   PYTHONPATH=src python scripts/setup_db.py --check  # verify only
   ```

   It enables the `vector` extension, creates every table the API uses plus LangGraph's checkpoint
   tables, and ends with `READY` (exit code 0) or `NOT READY` and a list of what is missing. It is safe
   to run again at any time. The API also creates its own tables at startup, so this step mainly
   catches permission and connection problems **before** the first deploy.
5. If the extension step fails with a permission error, enable **vector** under Database → Extensions
   and re-run.

Backups: Supabase's free plan has no point-in-time restore. Before launch, decide whether that is
acceptable or whether to upgrade (see section 10).

---

## 5. Backend — Railway **(needs account)**

1. New project → deploy from the GitHub repo. Set the service's **Root Directory** to `backend`.
   Railway reads `backend/railway.json`: it builds `backend/Dockerfile`, checks `GET /` and restarts
   on failure.
2. Add every backend variable from section 3. Railway rebuilds on each variable change.
3. Under Networking, generate a public domain (or attach your own, e.g. `api.example.com`).
4. Check the deploy log: it should end with `Application startup complete` and show **no** `config |`
   warnings. A `AuthConfigError` means a Clerk variable is missing — that is the server refusing to
   start insecurely, not a bug.
5. `curl https://<api>/` → `{"status":"ok","service":"RequirementsAI"}`;
   `curl -i https://<api>/runs` → **401** (proves auth is on).

Running the same image anywhere else (Fly.io, a VM, etc.) works the same way:
`docker build -t requirements-ai-api backend` and run it with the same variables and `-p 8017:8017`.
`make docker-build` / `make docker-run` do this locally.

Start with **one instance**. Run quotas, paused reviews and checkpoints all live in the database, so
scaling out should work, but it has not been tested; each instance also opens its own database
connections, which matters on small hosted plans.

---

## 6. Login — Clerk **(needs account)**

1. Create an application; enable the sign-in methods you want (email, Google, …).
2. **Development first**: copy the publishable key (`pk_test_…`), and the Frontend API URL → that is
   `CLERK_ISSUER`; `CLERK_JWKS_URL` is the same host + `/.well-known/jwks.json`.
3. **Allowed origins**: once the frontend has a URL (section 7), add it to the application's allowed
   origins, and use the same origin in `CLERK_AUTHORIZED_PARTIES` and `CORS_ORIGINS`.
4. **Going live**: create the *production instance* in Clerk. It needs your own domain and a few DNS
   records, then issues `pk_live_…` keys and a new issuer URL. Swap all four values
   (`VITE_CLERK_PUBLISHABLE_KEY`, `CLERK_ISSUER`, `CLERK_JWKS_URL`, and the origin settings) and redeploy
   both sides. Test-instance users do not carry over.

Sessions: the app sends Clerk's short-lived session token on every call and fetches a fresh one each
time, so there is no token to refresh by hand.

---

## 7. Frontend — Cloudflare Pages **(needs account)**

1. Create a Pages project from the GitHub repo.
2. Build settings: **Root directory** `frontend` · **Build command** `npm run build` ·
   **Build output directory** `dist`. Use Node 20 or newer (set `NODE_VERSION` if the default is older).
3. Add the two `VITE_` variables from section 3, then deploy.
4. Check that a deep link such as `https://<site>/new` loads the app instead of a 404 — `public/_redirects`
   provides the single-page-app fallback. `public/_headers` adds basic security headers and long-term
   caching for the hashed files in `/assets`.
5. Optionally attach your domain (e.g. `app.example.com`). Update `FRONTEND_URL`,
   `CLERK_AUTHORIZED_PARTIES`, `CORS_ORIGINS` and Clerk's allowed origins to match.

---

## 8. Payments — Stripe **(needs account)**

Stay in **test mode** until the smoke test passes.

1. **Products**: create two recurring monthly prices — Individual **$29** and Team **$99**. Copy each
   `price_…` id into `STRIPE_PRICE_INDIVIDUAL` / `STRIPE_PRICE_TEAM`.
2. **API key**: copy the secret key into `STRIPE_SECRET_KEY`.
3. **Webhook**: Developers → Webhooks → add an endpoint
   `https://<api>/billing/webhook` listening to exactly:
   `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`.
   Copy its signing secret (`whsec_…`) into `STRIPE_WEBHOOK_SECRET`.
   The plan only ever changes from these signed events — never from the browser returning from Checkout.
4. **Customer portal**: enable it in the Stripe billing settings so "Manage billing" can open it (cancel,
   change card, switch plan).
5. **Test cards**: `4242 4242 4242 4242`, any future date, any CVC. A declined card is `4000 0000 0000 0002`.
6. **Going live**: repeat steps 1–4 with live mode and replace all four Stripe variables.

Locally, the Stripe CLI can forward webhooks to a dev server: `stripe listen --forward-to localhost:8017/billing/webhook`
(it prints a temporary `whsec_…` for `STRIPE_WEBHOOK_SECRET`).

---

## 9. Smoke test

Run it on the real URLs, in test mode, with a brand-new account:

- [ ] `GET /` is `ok`; `GET /runs` without a token is **401**
- [ ] The site shows the Clerk sign-in screen; signing up works; the user menu shows the account
- [ ] The banner reads **0 of 3 free runs used this month**
- [ ] A run with human review on pauses after each stage; approve through all four; it completes
- [ ] The banner reads **1 of 3**; the run appears on the dashboard
- [ ] Exports download in all four formats and open (Excel, Markdown, Jira CSV, JSON)
- [ ] A **second** account cannot see the first account's run: pasting its `/run/<id>` URL shows "Run not found"
- [ ] Use two more runs (they may be small); the 4th attempt shows the upgrade prompt and nothing runs
- [ ] **Upgrade — Individual**: pay with the test card; on return the banner says "Activating your plan…", then
      "Individual plan — unlimited runs"
- [ ] The Stripe dashboard shows the webhook delivered with a 200
- [ ] Start another run: no limit. **Manage billing** opens the portal; cancel there, and the banner
      returns to the free count within a minute
- [ ] Railway logs show no errors and no unexpected `config |` warnings

---

## 10. Operating it

**Logs**: Railway → Deployments → Logs. Every request is logged with status and duration; pipeline
stages and LLM failures are logged with their run's thread id.

**Rollback**: Railway → Deployments → redeploy a previous build. Database changes are additive
(`CREATE … IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`), so an older build still works against a newer database.

**Cost controls**: set a monthly spend limit on the OpenAI key. The free limit of 3 runs per account per
month bounds what each free user can cost, but the cost of one run has not been measured yet: during the
smoke test, note the OpenAI usage before and after one typical run and work out what a launch-day spike of
free sign-ups would cost. Watch usage daily in the first week.

**Backups**: Supabase free has none you can restore from; export with `pg_dump` on a schedule or move
to a paid plan once real data matters.

**Changing prices or limits**: the limit is `FREE_RUNS_PER_MONTH`; prices live in Stripe (create a new price,
update the `STRIPE_PRICE_*` variable — existing subscribers keep their old price).

**Known gaps** (also in the plan): "Team" is a plan level only, with no shared workspace; the Jira CSV
format has not been tried against a real Jira import; there is no error-monitoring service yet.
