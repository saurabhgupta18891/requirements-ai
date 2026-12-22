# Implementation Plan

## Overview

Six phases, each ending with a working and tested slice. Nothing half-finished moves to the next phase.

| Phase | Focus | Duration | Status |
|-------|-------|----------|--------|
| 1 | Backend foundation | Week 1–2 | 🟡 In progress (scaffold done) |
| 2 | Quality layer | Week 3–4 | ⬜ Not started |
| 3 | Frontend core | Week 5–6 | ⬜ Not started |
| 4 | HITL review | Week 7 | ⬜ Not started |
| 5 | Impact Analysis | Week 8–9 | ⬜ Not started |
| 6 | Auth + Export + Billing | Week 10 | ⬜ Not started |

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
- [ ] Database init script (`backend/init-db.sql`) — creates tables + pgvector
- [ ] `acceptance_criteria` agent (stage 3 of pipeline)
- [ ] `workflow_config.yml` updated with stage 3
- [ ] Verify full pipeline runs against real LLM API

#### DevOps
- [ ] `docker-compose.yml` for local PostgreSQL + pgvector
- [ ] `Makefile` with `make dev`, `make test`, `make db-init`

### Tests
```
backend/tests/
├── test_models.py           # Requirement model: priority normalization, field coercion
├── test_llm.py              # parse_llm_json_response: fenced code blocks, wrapped objects
├── test_agents.py           # feature_to_story / story_to_task with mock LLM
├── test_api.py              # /start returns 200 with valid input (mock LLM)
└── test_session_store.py    # write_session / get_last_session
```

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
- [ ] `requirements_rules.json` — writing rules for each level (story, task, AC)
- [ ] `agents/guidelines_validation.py` — LLM scorer (0–100 per item, reason)
- [ ] `agents/guidelines_regenerate.py` — rewrites low-scoring items only
- [ ] Wire validate → regenerate loop into `workflow.py` routing
- [ ] `workflow_config.yml` updated with `guidelines_validation_level` per stage

#### Two-Step Deduplication
- [ ] `tools/embeddings.py` — embed text via OpenAI, batch calls, rate-limit backoff
- [ ] `tools/requirement_dedup.py` — cosine top-K search against `requirement_embeddings` table
- [ ] LLM verifier step in dedup: `DedupVerdict` model, `verify_similarity` prompt
- [ ] Graceful degradation: LLM fail → embedding-only; embedding fail → keep as new
- [ ] `corpus` table seeded with sample requirements for testing

#### Promotion Gate
- [ ] `agents/downstream_promotion.py` — structural checks (every task has ≥1 AC, etc.)
- [ ] Wire promotion gate into `workflow_config.yml` for the last stage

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
- [ ] `frontend/` — Vite + React 18 + TypeScript
- [ ] Install: `react-router-dom`, `@tanstack/react-query`, `tailwindcss`, Google Fonts (Sora + IBM Plex Sans/Mono)
- [ ] Design tokens in `src/styles/tokens.css` (all colors, type scale)

#### Pages + Components
- [ ] `AppShell.tsx` — top nav + left sidebar layout
- [ ] `Dashboard.tsx` — list of runs with status badges
- [ ] `NewRun.tsx` — `ProductContextForm` + `FeatureRequestInput` + options
- [ ] `PipelineView.tsx` — `PipelineSidebar` + `StagePanel`
- [ ] `RequirementCard.tsx` — ID chip, title, description, priority, status badge
- [ ] `StatusBadge.tsx` — pending | approved | rejected | existing | ai-generated
- [ ] `EmptyState.tsx` — empty stage with "Generate" CTA
- [ ] `GenerateButton.tsx` — primary CTA with loading/streaming state

#### API layer
- [ ] `utils/api.ts` — typed `startRun()`, `getRun()`, `getConfig()` wrappers
- [ ] `hooks/useRun.ts` — polling for run status during generation

### Tests
```
frontend/tests/
├── RequirementCard.test.tsx   # renders title, ID, correct status badge color
├── StatusBadge.test.tsx       # all 5 states render correctly
├── ProductContextForm.test.tsx # required field validation
└── api.test.ts                # startRun() builds correct request shape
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
- [ ] `agents/review.py` — LangGraph `interrupt()` node, collects and applies decisions
- [ ] Wire review node into `workflow.py` routing (after each stage when `hitl_enabled`)
- [ ] `POST /api/v1/runs/:id/resume` applies decisions via `Command(resume=...)`
- [ ] `review_records` table write on each decision

#### Frontend
- [ ] `ReviewModal.tsx` — full edit form, approve/reject/edit with comment
- [ ] Review controls on `RequirementCard` — inline approve + "Review →" button
- [ ] Bulk actions toolbar — select all, bulk approve, bulk reject
- [ ] `hooks/useReview.ts` — accumulate decisions, submit on "Submit review"
- [ ] `utils/api.ts` — `resumeRun(runId, decisions)` call

### Tests
```
backend/tests/
├── test_review_node.py        # interrupt fires, resume applies decisions correctly
└── test_resume_api.py         # POST /resume: approved items flow forward, rejected held

frontend/tests/
├── ReviewModal.test.tsx        # approve/reject/edit interactions, comment required on reject
└── useReview.test.ts           # decision accumulation, submit payload shape
```

**Phase 4 done when:** End-to-end HITL flow: start run → pause at stories → user reviews → resume → tasks generated.

---

## Phase 5 — Impact Analysis

**Goal**: After review, users see which existing services and tests are affected by new requirements.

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

**Phase 5 done when:** After review, impact results appear in the UI for at least one service node in Neo4j.

---

## Phase 6 — Auth + Export + Billing

**Goal**: Users log in, have isolated runs, can export results, and are on a free or paid tier.

### What to build

#### Auth (Clerk)
- [ ] Install `@clerk/clerk-react` in frontend, `python-clerk-backend-api` in backend
- [ ] `AppShell` — Clerk `<SignIn>` / `<UserButton>` components
- [ ] Backend middleware: validate Clerk JWT on all `/api/v1/*` routes
- [ ] All DB queries scoped to `user_id` from JWT

#### Export
- [ ] `tools/export.py` — Excel (openpyxl, one sheet per stage), Markdown, JIRA CSV, JSON
- [ ] `GET /api/v1/runs/:id/export?format=...` — streams file download
- [ ] `ExportModal.tsx` — format selector + stage checkboxes

#### Stripe Billing
- [ ] Stripe free tier: 3 full pipeline runs/month
- [ ] `tools/usage.py` — count runs per user per month in DB
- [ ] `POST /api/v1/billing/checkout` — Stripe Checkout session
- [ ] `UsageBanner.tsx` — "2 of 3 free runs used this month"
- [ ] Paid plan: unlimited runs, $29/month (individual) or $99/month (team)

### Tests
```
backend/tests/
├── test_auth_middleware.py    # valid JWT passes, missing/expired JWT returns 401
├── test_export.py             # Excel output has correct sheets, Markdown valid
└── test_usage.py              # run count increments, limit enforced at 3

frontend/tests/
├── ExportModal.test.tsx       # format selection, download triggered
└── UsageBanner.test.tsx       # correct count display, upgrade CTA visible at limit
```

**Phase 6 done when:** New user can sign up, run 3 free pipeline runs, see usage counter, upgrade to paid, export results as Excel.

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
│   │   │   ├── impact_analysis.py        # Phase 5
│   │   │   └── downstream_promotion.py   # Phase 2
│   │   ├── tools/
│   │   │   ├── models.py
│   │   │   ├── llm.py
│   │   │   ├── embeddings.py             # Phase 2
│   │   │   ├── requirement_dedup.py      # Phase 2
│   │   │   ├── ia_client.py              # Phase 5
│   │   │   ├── export.py                 # Phase 6
│   │   │   ├── usage.py                  # Phase 6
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
├── impact-analysis/                      # Phase 5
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
