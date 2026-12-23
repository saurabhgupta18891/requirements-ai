# Implementation Plan

## Overview

Nine phases, each ending with a working and tested slice. Nothing half-finished moves to the next phase.

Checklist legend: `[x]` done · `[~]` partially done · `[ ]` not started. Status last audited against the code on 2026-12-23.

| Phase | Focus | Duration | Status |
|-------|-------|----------|--------|
| 1 | Backend foundation | Week 1–2 | 🟢 Done — verified with real LLM + Postgres (2026-12-23) |
| 2 | Quality layer | Week 3–4 | 🟢 Done — verified with real LLM, embeddings and pgvector (2026-12-23); see notes in Phase 2 |
| 3 | Frontend core | Week 5–6 | 🟢 Done — UI clicked through in a browser against the live stack (2026-12-23) |
| 4 | HITL review | Week 7 | 🟢 Done — verified end-to-end in a browser against real LLM + Postgres (2026-12-23); see notes in Phase 4 |
| 5 | Test case generation | Week 8 | 🟢 Done — verified with real LLM and in a browser (2026-12-23); see notes in Phase 5 |
| 6 | Export + quality hardening | Week 9 | 🟢 Done — verified on a real run and in a browser (2026-12-23); export moved forward from the old Auth + Export + Billing phase |
| 7 | Auth + Billing | Week 10 | 🟡 Code done and verified with locally generated keys and signed test webhooks; waiting on Clerk + Stripe accounts to verify against the real services |
| 8 | Deployment + Launch | Week 11 | ⬜ Not started |
| 9 | Impact Analysis | After launch | ⬜ Deferred until real users have approved the product (needs Neo4j + a second service) |

---

## Phase 1 — Backend Foundation

**Goal**: Pipeline runs end-to-end. `/start` accepts feature requests, generates user stories + tasks, returns JSON. All data models solid.

### What to build

#### Backend
- [x] `WorkflowState` TypedDict with LangGraph reducers (`tools/models.py`)
- [x] LangGraph `StateGraph` with PostgreSQL checkpointer (`workflow.py`)
- [x] Config-driven stage loading from `workflow_config.yml`
- [x] `feature_to_story` agent (`agents/feature_to_story.py`)
- [x] `story_to_task` agent (`agents/story_to_task.py`)
- [x] LLM client factory (`tools/llm.py`)
- [x] PostgreSQL session store (`tools/session_store.py`)
- [x] FastAPI entrypoint with `/start`, `/resume`, `/session` (`app.py`)
- [x] Database init script (`backend/init-db.sql`) — pgvector extension + `runs` table
- [x] Remaining tables in `init-db.sql`: `requirement_embeddings` (Phase 2; also holds the seeded corpus, `source = 'corpus'`), `review_records` (Phase 4)
- [x] `task_to_acceptance` agent (stage 3 of pipeline) (`agents/task_to_acceptance.py`)
- [x] `workflow_config.yml` updated with stage 3
- [x] Run persistence to PostgreSQL `runs` table (`tools/run_store.py`) + `GET /runs`, `GET /runs/{id}`, `GET /config`
- [x] Structured logging to `logs/` (`logging_config.py`)
- [x] Verified full pipeline against the real LLM API + local Postgres (2026-12-23): 2 feature requests → 5 stories, 10–14 tasks, 32–53 acceptance criteria in 65–115 s; run persisted and readable via `GET /runs` and `GET /runs/{id}`

#### DevOps
- [x] `docker-compose.yml` for local PostgreSQL + pgvector
- [x] `Makefile` with `make dev`, `make frontend`, `make test`, `make db-up`, `make db-init`, `make seed-corpus`, `make lint`

### Tests
```
backend/tests/
├── test_models.py           # Requirement model: priority normalization, field coercion
├── test_llm.py              # parse_llm_json_response: fenced code blocks, wrapped objects
├── test_agents.py           # feature_to_story / story_to_task with mock LLM
├── test_api.py              # /start returns 200 with valid input (mock LLM)
└── test_session_store.py    # write_session / get_last_session
```
All five files exist (DB and LLM are mocked; nothing needs a network or database).

**Test command:**
```powershell
cd backend
$env:PYTHONPATH="$PWD\src"
python -m pytest tests/ -q
```

**Phase 1 done when:** `POST /start` with 2 feature requests returns user stories + tasks, all tests pass.

---

## Phase 2 — Quality Layer

**Goal**: Generated requirements meet quality bar before reaching the user. Duplicates are detected and flagged.

### What to build

#### Guidelines Validation Loop
- [x] `requirements_rules.json` — writing rules for each level (story, task, AC)
- [x] `agents/guidelines_validation.py` — LLM scorer (0–100 per item, reason); fail-open if the scorer is unavailable
- [x] `agents/guidelines_regenerate.py` — rewrites low-scoring items only (ids, level and parent links are preserved)
- [x] Wire validate → regenerate loop into `workflow.py` routing (bounded by `max_regeneration_loops`)
- [x] `workflow_config.yml` has `guidelines_validation_level` per stage
- [x] Per-run options on `/start`: `guidelines_enabled`, `guidelines_compliance_threshold`, `max_regeneration_loops`

#### Two-Step Deduplication
- [x] `tools/embeddings.py` — embed text via OpenAI-compatible endpoint, batch calls, rate-limit backoff
- [x] `tools/requirement_dedup.py` — cosine top-K search against `requirement_embeddings` table (pgvector)
- [x] LLM verifier step in dedup: `DedupVerdict` model, `verify_similarity` prompt
- [x] Graceful degradation: LLM fail → embedding-only; embedding/search fail → keep as new
- [x] `agents/delta_requirement.py` — workflow node: duplicates are removed from the stage output and recorded in `<stage>_existing`
- [x] Corpus seeding: `backend/seed/corpus.json` + `make seed-corpus` (writes to `requirement_embeddings`)
- [x] Per-run options on `/start`: `dedup_enabled`, `dedup_threshold`
- Note: generated requirements are **not** written back to `requirement_embeddings`; only seeded/existing ones are matched against.

**Real-service verification (2026-12-23)**
- Validation loop: fired on real runs (e.g. 9 of 10 tasks scored below 90, were rewritten, and re-scored ≥ 96 avg). Promotion gate passed on every run.
- Dedup, measured with `text-embedding-3-small` + the LLM verifier: a true duplicate of a seeded story scored 0.92 and was flagged; a vague paraphrase ("Email login", 0.73–0.78) was correctly kept because the verifier judged it a different scope; unrelated items scored 0.26–0.65. The 0.85 default is fine — lowering it only adds verifier calls.
- Not demonstrated end to end: a full `/start` run in which the *generated* story matched the seed. Generated wording varies per run ("Implement email/password sign-in form" scored below 0.85), so that depends on the LLM's phrasing. The flagging path itself is covered by the real-service check above and by `test_pipeline_quality.py`.
- A local `backend/.env` copied from `.env.example` overrides `DEDUP_SIMILARITY_THRESHOLD`; per-run `dedup_threshold` on `/start` overrides both.

#### Promotion Gate
- [x] `agents/downstream_promotion.py` — structural checks (story→task→AC links, non-empty text); report-only, result in `plugin_data["promotion_gate"]`
- [x] Wired into `workflow_config.yml` for the last stage (`task_to_acceptance`)

### Tests
```
backend/tests/
├── test_guidelines_validation.py   # score calculation, loop termination
├── test_requirement_dedup.py       # embedding match, LLM verify, graceful degrade
├── test_promotion_gate.py          # structural rule violations
└── test_pipeline_quality.py        # full pipeline with mock LLM: dedup + validate
```

**Phase 2 done when:** Pipeline runs with validation loop active; duplicate detection flags a seeded corpus match; all new tests pass.

---

## Phase 3 — Frontend Core

**Goal**: React app shows the pipeline. Users can start a run, watch stages populate, and see items — no review interaction yet.

### What to build

#### Setup
- [x] `frontend/` — Vite + React 18 + TypeScript
- [x] Installed: `react-router-dom`, `tailwindcss`, `@tanstack/react-query`, Vitest + Testing Library
- [x] Google Fonts (Sora + IBM Plex Sans/Mono) loaded in `index.html`
- [x] Design tokens in `src/styles/tokens.css`

#### Pages + Components
- [x] `AppShell.tsx` — top nav + layout (no left sidebar; the pipeline sidebar lives in `PipelineView`)
- [x] `Dashboard.tsx` — list of runs, loaded from the backend (`GET /runs`); the old localStorage store was removed
- [x] `NewRun.tsx` — `ProductContextForm` + `FeatureRequestInput` + model option
- [x] `PipelineView.tsx` — `PipelineSidebar` + `StagePanel`
- [x] `RequirementCard.tsx` — ID chip, title, description, priority, status badge, status-coloured left border
- [x] `StatusBadge.tsx` — pending | approved | rejected | existing | ai-generated (priority moved to `PriorityBadge.tsx`)
- [x] `EmptyState.tsx` — empty stage with optional "Generate" CTA
- [x] `GenerateButton.tsx` — primary CTA with loading state

#### API layer
- [x] `utils/api.ts` — `startRun()`, `getRun()`, `listRuns()`, `getConfig()`, plus `buildStartRunPayload()`
- [x] `hooks/useRun.ts` (polls while status is `running`/`pending`), `hooks/useRuns.ts`
- [x] Dedup matches are saved with the run (`runs.existing_matches`, returned by `GET /runs/{id}`) and shown in the Pipeline view: a "Matched existing requirements" section per stage, plus "+N existing" in the sidebar
- [x] Click-through verified in headless Chrome against the live backend and a real LLM (30/30 checks: validation, real run, tab switching, dashboard refresh, reload/deep-link, not-found, duplicate display)
- Known gap: `POST /start` is synchronous, so stages appear when the run finishes, not incrementally. True "populate in real time" needs a background-run or streaming backend change.

### Tests
```
frontend/tests/
├── RequirementCard.test.tsx   # renders title, ID, correct status badge color
├── StatusBadge.test.tsx       # all 5 states render correctly
├── ProductContextForm.test.tsx # required field validation
├── api.test.ts                # startRun() builds correct request shape
└── components.test.tsx        # GenerateButton, EmptyState, PipelineSidebar, StagePanel, polling rule
```

**Test command:**
```powershell
cd frontend
npm run test
```

**Phase 3 done when:** Can start a run from the UI, see user stories populate in real time, navigate between stages.

---

## Phase 4 — HITL Review

**Goal**: Users can approve, reject, and edit each item. The pipeline pauses and resumes correctly.

### What to build

#### Backend
- [x] `agents/review.py` — per-stage `review_{sid}` node calls `interrupt()`, validates and applies decisions (approve / reject / edit)
- [x] Review nodes routed in `workflow.py` after each stage's post-generation chain; skipped when `hitl_enabled` is false
- [x] `POST /resume` validates decisions against the pending items (409 if not waiting, 422 if invalid) and resumes via `Command(resume=...)`
- [x] `review_records` table (`tools/review_store.py`) written on every explicit decision; `GET /runs/{id}/reviews` reads it
- [x] `runs.rejected_requirements` persisted; `duration_ms` accumulates across resumes

#### Frontend
- [x] `ReviewModal.tsx` — edit form, approve/reject/edit; a comment is required on reject
- [x] Review controls on `RequirementCard` — checkbox, inline Approve, "Review →", Undo
- [x] `ReviewToolbar.tsx` — select all, approve selected, reject selected (with reason), "N of M decided", Submit review
- [x] `hooks/useReview.ts` — pure reducer accumulating decisions; `useSubmitReview` posts them
- [x] `utils/api.ts` — `resumeRun(threadId, decisions, modelAlias?)`
- [x] "Human review after each stage" option on New Run; "awaiting review" status; "needs review" marker in the sidebar; "Rejected in review" section

#### Design decisions
- Reject requires a reason. Edit means "approved with changes". Undecided items default to approved.
- Rejected items are held in `rejected_requirements[<stage key>]` and are not passed to the next stage.
- A review pauses after each stage, so a run can sit in `interrupted` for as long as needed; reloading the page resumes the same review (pending items come from the checkpoint).
- An edited card keeps the approved (green) border plus an "edited" chip; amber is reserved for pending.

### Tests
```
backend/tests/
├── test_review_node.py        # interrupt fires, resume applies decisions correctly
└── test_resume_api.py         # POST /resume: approved items flow forward, rejected held

frontend/tests/
├── ReviewModal.test.tsx        # approve/reject/edit interactions, comment required on reject
└── useReview.test.ts           # decision accumulation, submit payload shape
```

**Phase 4 done when:** End-to-end HITL flow: start run → pause at stories → user reviews → resume → tasks generated. ✅ Verified in a browser: 32/32 checks (pause per stage, approve/reject/edit/bulk, reload mid-review, audit rows, no console errors).

---

## Phase 5 — Test Case Generation

**Goal**: A 4th pipeline stage turns each acceptance criterion into concrete test cases, with the same quality checks and human review as the earlier stages.

```
feature_request → user_stories → tasks → acceptance_criteria → test_cases
```

### What to build

#### Backend
- [x] `agents/ac_to_testcase.py` — batched prompt; parent task and story passed as context; 1–2 cases per criterion (`functional` / `negative` / `edge`); every case traces to its criterion via `parent_ids` and inherits its priority
- [x] `Requirement` model: level `test_case` plus optional `test_type`, `preconditions`, `steps` (`[{action, expected}]`), `expected_result`; state keys `test_cases`, `test_cases_existing`
- [x] `workflow_config.yml`: stage `ac_to_testcase` with the full post-generation chain (dedup → guidelines validate/regenerate → promotion gate → review); the old parallel `testcase` entry on the story stage is removed
- [x] `enabled_flag: tc_enabled` — the stage is skipped for a run when "Generate test cases" is off (`_next_stage` in `workflow.py`)
- [x] `requirements_rules.json`: `test_case` rules (TC1–TC6); regenerate and validation prompts include steps / expected result
- [x] Promotion gate coverage checks: every acceptance criterion has a test case; each case has a known parent, steps and an expected result
- [x] Review node: `test_type`, `preconditions`, `steps`, `expected_result` are editable; audit diff stays JSON-serialisable
- [x] Persistence: `runs.test_cases` + `runs.tc_count` (also in `init-db.sql`), returned by `GET /runs` and `GET /runs/{id}`
- [x] Seed corpus gains 3 test-case entries for dedup

#### Frontend
- [x] "Test Cases" as the 4th stage in the sidebar; "needs review" marker and review landing work as for other stages
- [x] `TestCaseDetails.tsx` — type chip, preconditions, numbered steps with expected results, overall expected result
- [x] `ReviewModal` — test type, preconditions, step editor (add / remove / edit), expected result
- [x] A pending edit is previewed on the card before the review is submitted
- [x] "Generate test cases" checkbox on New Run (on by default; `tc_enabled: false` is sent only when switched off)
- [x] Dashboard shows the test case count; acceptance-criteria cards show "N tests"

#### Design decisions
- Test cases are generated from acceptance criteria, not stories: criteria are already Given/When/Then and carry the trace links.
- Test cases reuse the `Requirement` model and the whole quality/review machinery rather than a separate model.
- The promotion gate stays on the acceptance-criteria stage too, so structure is still reported when test generation is off.
- Runs without test cases (older runs, or generation switched off) simply show an empty Test Cases stage.

### Tests
```
backend/tests/
└── test_testcase_agent.py      # model coercion, agent output handling, gating, quality chain, gate coverage, review edits
                                # (+ 4-stage pause/resume in test_resume_api.py, tc columns in test_run_store.py)

frontend/tests/
└── testCases.test.tsx          # card, 4th stage, "N tests", dashboard, New Run option, modal step editing, computeEdits
```

**Phase 5 done when:** Run produces test cases for every acceptance criterion, they can be reviewed/edited/rejected, and they appear in the run, dashboard and audit trail. ✅ Verified against real OpenAI + Postgres (every AC covered, promotion gate passed) and in a browser.

---

## Phase 6 — Export + Quality Hardening

**Goal**: A finished run can leave the app in the formats teams actually use, and the test-case output is tighter. Export was moved forward from the old Auth + Export + Billing phase because it needs no new services; Impact Analysis (Neo4j + a second service) follows it.

### What to build

#### Export (backend)
- [x] `tools/export.py` — pure builders for `json`, `markdown`, `xlsx` (one sheet per stage + a Summary sheet) and `jira_csv`; spreadsheet formula-injection guard (cells starting with `= + - @` are neutralised)
- [x] `GET /runs/{id}/export?format=<json|markdown|xlsx|jira_csv>&stages=<comma list>` — streams a download with a safe filename; 404 for an unknown run, 422 for an unknown format or stage
- [x] Only kept items are exported (rejected items stay out); traceability (`parent_ids`) is included in every format
- [x] Jira CSV mapping: story → Story, task → Task, acceptance criterion → Sub-task, test case → Test; MUST/SHOULD/COULD/WONT → Highest/High/Medium/Low; `Issue Id` / `Parent Id` columns for the importer

#### Export (frontend)
- [x] `ExportModal.tsx` — format selector + stage checkboxes (stages without items are disabled); "Export" button on the run page
- [x] `utils/api.ts` — `exportRun(threadId, format, stages)` downloads the file

#### Quality hardening
- [x] Test-case prompt: concrete test data in steps, an observable expected result on every step, no "response is received"-style filler
- [x] Promotion gate: flag test-case steps that have no expected result (`tc_steps_have_expected`)
- [x] `ruff` installed and clean on `backend/src` and `backend/tests` (`backend/ruff.toml` selects correctness rules only: E4, E7, E9, F, B); fixed the findings (missing `raise … from`, explicit `zip(strict=…)`, blind `pytest.raises`, unused imports)

### Tests
```
backend/tests/
├── test_export.py              # each format's content, stage filter, injection guard, sheet layout, Jira mapping, API errors
└── test_testcase_agent.py      # (extended) prompt rules, new gate rule

frontend/tests/
└── ExportModal.test.tsx        # format + stage selection, disabled empty stages, download call
```

**Phase 6 done when:** From a finished run you can download Excel, Markdown, JSON and Jira CSV with the chosen stages, opened and checked against a real run. ✅ Verified on a real run (4 stories, 7 tasks, 24 criteria, 34 tests): all formats downloaded from the browser, Jira CSV has no dangling parents, unknown format/stage return 422. The tightened test-case prompt now produces concrete test data and an observable result on every step.

---

## Phase 7 — Auth + Billing

**Goal**: Users log in, only ever see their own runs, and are on a free or paid tier. This is the last feature work before deployment.

### Design
- **Auth**: Clerk. The frontend sends the Clerk session token as `Authorization: Bearer …`; the backend verifies it against Clerk's JWKS (RS256, issuer and `azp` checked) with PyJWT — no Clerk SDK call per request. `AUTH_ENABLED=false` (the default) keeps today's single-user local mode, where every run belongs to the user `local`; it must be `true` in production.
- **Isolation**: every run carries a `user_id`. Reading, resuming, exporting or reviewing a run that belongs to someone else returns 404 (never 403, so ids cannot be probed). Runs saved before this phase have no owner and are visible only in local mode.
- **Usage**: one row per started run in `usage_events` (a resume is not a new run), counted per calendar month (UTC). The slot is reserved before the pipeline starts and released if it fails to start, so concurrent starts cannot overshoot the limit and failed runs are not charged.
- **Free tier**: 3 runs per month; the 4th `POST /start` returns `402` with the usage so the UI can offer an upgrade.
- **Paid**: Individual $29/month and Team $99/month, both unlimited runs. Prices live in Stripe; the app only holds the two price ids. "Team" is a plan level only — shared team workspaces are not part of this phase.
- **Billing state** comes from Stripe webhooks (signature verified), never from the browser redirect: `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`. A user is paid while the subscription is `active` or `trialing`.

### What to build

#### Backend
- [x] `tools/auth.py` — Clerk JWT verification (JWKS, RS256 only — algorithm-confusion and `alg: none` tokens are rejected), `current_user` dependency (401 for missing / invalid / expired / wrong issuer or `azp`); the server refuses to start with `AUTH_ENABLED=true` and no Clerk settings
- [x] `runs.user_id` column (+ index); `write_run`, `list_runs`, `get_run` scoped to the user; ownership check on `/resume`, `/export`, `/reviews`, `/runs/{id}`
- [x] `tools/usage.py` — `usage_events` table; reserve / release / count for the month; plan lookup from `subscriptions`
- [x] `tools/billing.py` — `subscriptions` table, Stripe Checkout + customer portal sessions, webhook handling (an older event never overwrites a newer one)
- [x] Endpoints: `GET /billing/usage`, `POST /billing/checkout {plan}`, `POST /billing/portal`, `POST /billing/webhook`
- [x] Settings (documented in `backend/.env.example`): Clerk issuer / JWKS URL / authorized parties; Stripe secret key, webhook secret, two price ids; frontend URL for return links; `FREE_RUNS_PER_MONTH`; `CORS_ORIGINS`
- [x] `/session/*` routes require auth (they were open)

#### Frontend
- [x] `@clerk/clerk-react`: `ClerkProvider`, sign-in screen when signed out, `UserButton` in the header; no Clerk key → local mode with no sign-in
- [x] API client attaches the session token (including export downloads)
- [x] `UsageBanner.tsx` — "2 of 3 free runs used this month", upgrade buttons (Individual / Team), "Manage billing" for paid users, refresh after returning from Stripe
- [x] New Run: a `402` shows the upgrade prompt instead of a generic error

### Tests
```
backend/tests/
├── test_auth.py               # valid token passes; missing / expired / wrong issuer / wrong azp / bad signature → 401; local mode
├── test_isolation.py          # user B cannot list, read, resume, export or review user A's run
├── test_usage.py              # reserve / release, monthly window, limit at 3, paid unlimited
└── test_billing.py            # checkout session, webhook signature, plan changes, portal

frontend/tests/
└── UsageBanner.test.tsx       # count display, upgrade CTA at the limit, paid state, 402 handling
```

### Needs from you before this can run for real
- A Clerk application (publishable key, JWKS URL, issuer) and a Stripe account with two recurring prices ($29 and $99) and a webhook secret. Until those exist the code is verified with locally generated keys and signed test webhooks only, not against Clerk or Stripe themselves.

**Phase 7 done when:** New user can sign up, run 3 free pipeline runs, see usage counter and upgrade to paid; every run is visible only to its owner.

**Status:** Code, unit tests (backend 301, frontend 145) and a real-stack check are done; the real-stack check ran the backend with auth on against real Postgres and a real LLM (19 of 19 checks): token rejection cases, per-user isolation on every endpoint, the 402 at the free limit, and a real run counted against its owner. Concurrency was checked on the real database (8 simultaneous starts at 2 of 3 used: exactly 1 allowed). **Not yet verified against Clerk or Stripe themselves** — that needs the accounts above; the sign-in screen, a real Checkout payment and a live webhook are first exercised in Phase 8.

---

## Phase 8 — Deployment + Launch

**Goal**: The product is live for real users, then announced on Product Hunt. Impact Analysis (Phase 9) is built only after real users have approved the product.

### What to build
- [ ] Production config: all secrets from environment variables (Clerk, Stripe, OpenAI, database); `AUTH_ENABLED=true`; CORS restricted to the real frontend origin
- [ ] Backend on Railway (hobby plan), PostgreSQL + pgvector on Supabase, frontend on Cloudflare Pages — see `docs/DEPLOYMENT_OPTIONS.md`
- [ ] Dockerfile + start command for the backend; database initialised from `backend/init-db.sql`; corpus seeded
- [ ] Stripe webhook endpoint registered against the production URL; Clerk production instance and allowed origins
- [ ] Smoke test on production: sign up → free run → hit the free limit → upgrade → export
- [ ] Error monitoring and a spend cap on the LLM key
- [ ] Product Hunt launch: listing, screenshots, short demo

**Phase 8 done when:** A stranger can sign up on the live URL, generate requirements, pay, and export.

---

## Phase 9 — Impact Analysis (after launch)

**Goal**: Build this only once real users have validated the product after deployment and the Product Hunt launch (Phase 8). After review, users see which existing services and tests are affected by new requirements.

### What to build

#### Neo4j Setup
- [ ] `impact-analysis/` directory — separate FastAPI service
- [ ] `impact-analysis/docker-compose.yml` — local Neo4j instance
- [ ] `impact-analysis/ingestion/github_ingest.py` — GitHub API → Neo4j nodes/edges
- [ ] Neo4j schema: Repository → Service → Module → Requirement → TestCase

#### Impact Analysis Service (:8019)
- [ ] `impact-analysis/src/pipeline.py` — ordered stage pipeline (SeedCollection → ... → BatchReport)
- [ ] `impact-analysis/src/stages/` — one file per stage
- [ ] `impact-analysis/src/app.py` — FastAPI with `POST /impact`, `GET /runs`
- [ ] JWT auth middleware (shared secret with RequirementsAI API)

#### RequirementsAI API integration
- [ ] `tools/ia_client.py` — HTTP client, JWT minting, retry logic (3x on 5xx)
- [ ] `agents/impact_analysis.py` — background worker node, fail-open
- [ ] `GET /api/v1/runs/:id/impact` proxies to IA service

#### Frontend
- [ ] `ImpactPanel.tsx` — affected services, impacted tests, proposed tests, risk badges
- [ ] Wire into `PipelineSidebar` — count badges update after IA returns

### Tests
```
impact-analysis/tests/
├── test_seed_collection.py     # embedding search returns expected candidates
├── test_relevance_filter.py    # LLM gate with mock LLM
├── test_pipeline.py            # full pipeline with mock Neo4j + mock LLM

backend/tests/
├── test_ia_client.py           # JWT minting, retry on 5xx, fail-open on error
└── test_impact_node.py         # background worker starts, errors don't block pipeline
```

**Phase 9 done when:** After review, impact results appear in the UI for at least one service node in Neo4j.

---

## Testing Strategy Summary

| Layer | Tool | What it covers |
|-------|------|---------------|
| Unit (backend) | pytest | Models, agents (mock LLM), tools |
| Integration (backend) | pytest + real DB | Pipeline end-to-end, session store, dedup |
| Unit (frontend) | Vitest + Testing Library | Components, hooks, API utils |
| E2E | Playwright | Full user flows: start run → review → export |
| Load | Locust | Concurrent users, pipeline throughput |

**CI on every push (GitHub Actions):**
1. `pytest tests/ -q` (backend unit)
2. `npm run test` (frontend unit)
3. Lint: `ruff check` (backend), `eslint` (frontend)

---

## Folder Structure (target state after all phases)

```
requirements-ai/
├── backend/
│   ├── src/
│   │   ├── agents/
│   │   │   ├── feature_to_story.py
│   │   │   ├── story_to_task.py
│   │   │   ├── task_to_acceptance.py     # Phase 1
│   │   │   ├── guidelines_validation.py  # Phase 2
│   │   │   ├── guidelines_regenerate.py  # Phase 2
│   │   │   ├── review.py                 # Phase 4
│   │   │   ├── ac_to_testcase.py         # Phase 5
│   │   │   ├── impact_analysis.py        # Phase 9
│   │   │   └── downstream_promotion.py   # Phase 2
│   │   ├── tools/
│   │   │   ├── models.py
│   │   │   ├── llm.py
│   │   │   ├── embeddings.py             # Phase 2
│   │   │   ├── requirement_dedup.py      # Phase 2
│   │   │   ├── ia_client.py              # Phase 9
│   │   │   ├── export.py                 # Phase 6
│   │   │   ├── usage.py                  # Phase 7
│   │   │   └── session_store.py
│   │   ├── app.py
│   │   ├── workflow.py
│   │   ├── workflow_config.yml
│   │   └── config.py
│   ├── tests/
│   ├── init-db.sql                       # Phase 1
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/                   # Phase 3+
│   │   ├── hooks/                        # Phase 3+
│   │   ├── pages/                        # Phase 3+
│   │   └── utils/                        # Phase 3+
│   ├── tests/
│   └── package.json
├── impact-analysis/                      # Phase 9
│   ├── src/
│   │   ├── stages/
│   │   └── app.py
│   └── ingestion/
├── docs/
│   ├── FRONTEND_DESIGN.md
│   ├── BACKEND_DESIGN.md
│   └── IMPLEMENTATION_PLAN.md
├── docker-compose.yml                    # Phase 1
└── README.md
```
