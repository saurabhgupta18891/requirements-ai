# Deployment Options

## Services Required

| # | Service | Purpose | Introduced in Phase |
|---|---------|---------|---------------------|
| 1 | **Frontend** (React/Vite static) | UI | 3 |
| 2 | **RequirementsAI API** (FastAPI) | Pipeline orchestration | 1 |
| 3 | **PostgreSQL + pgvector** | LangGraph checkpoints + embeddings | 1 |
| 4 | **LiteLLM proxy** | LLM gateway / spend tracking | 1 |
| 5 | **Impact Analysis API** (FastAPI) | Separate IA service | 9 |
| 6 | **Neo4j** | Knowledge graph | 9 |

**Launch (Phases 1–8):** 3 services — frontend, FastAPI backend, PostgreSQL+pgvector.
**After launch (Phase 9, Impact Analysis):** all 6.

---

## Cloudflare Free Tier — Not Compatible for Backend

Cloudflare Workers are the only compute option on the free tier, and they break this architecture in three fundamental ways:

### Hard incompatibilities

**1. CPU time limit: 10ms per request.**
LLM calls take 2–60 seconds. A single pipeline run calls the LLM 5–10 times. Workers time out before the first LLM response arrives. This is a hard limit, not a configuration.

**2. No persistent process.**
FastAPI + LangGraph requires a long-lived process with in-memory state. Workers are stateless, spawn-on-request, and killed after the request. Cannot run `uvicorn` or any persistent server.

**3. No pgvector.**
Cloudflare D1 is SQLite-based and has no extension support. pgvector is a PostgreSQL extension — LangGraph's `PostgresSaver` checkpointer requires it. No substitute exists in Cloudflare's ecosystem.

Neo4j has no Cloudflare equivalent at all.

### What Cloudflare CAN host (free)

| Component | Cloudflare product | Works? |
|-----------|-------------------|--------|
| Frontend | **Pages** | ✅ Perfect — unlimited static deploys |
| FastAPI backend | Workers | ❌ CPU timeout, no persistent process |
| PostgreSQL + pgvector | D1 | ❌ SQLite only, no pgvector |
| Neo4j | — | ❌ No equivalent |
| LiteLLM | Workers | ❌ Same CPU/process problem |

**Conclusion:** Use Cloudflare Pages for the frontend only. Everything else needs a different host.

---

## Recommended Low-Cost Stack (~$0–7/month)

For the MVP (Phases 1–4):

| Component | Host | Cost |
|-----------|------|------|
| Frontend | **Cloudflare Pages** | Free |
| FastAPI backend | **Railway** (hobby plan) | ~$5/mo |
| PostgreSQL + pgvector | **Supabase free tier** | Free (500MB, pgvector supported) |
| LiteLLM | Skip initially — call OpenAI directly | $0 |
| Neo4j (Phase 9) | **Neo4j Aura Free** | Free (50K nodes, 1 DB) |
| Impact Analysis API (Phase 9) | Second Railway service | ~$5/mo |

### Alternative: Fly.io free tier
- 3 shared-CPU VMs (256MB RAM each)
- Can run FastAPI server
- 256MB is tight for the full pipeline with embeddings loaded
- Good for early prototyping, may need upgrade before launch

---

## Product Hunt — Launch Platform, Not a Host

Product Hunt is a **product launch and discovery platform**, not a hosting provider. Services cannot be deployed there.

### What Product Hunt is

- A community website where makers announce new products
- Visitors upvote products they like — high-ranked launches get thousands of visitors in a day
- **Free to submit** a launch
- Drives early adopters, beta signups, and press attention

### How to use it

1. Host the app elsewhere (Railway, Fly.io, Supabase, etc.) — app must be live first
2. Create a Product Hunt submission with description, screenshots, and link to your app
3. Pick a launch day and promote to your network for upvotes
4. Traffic from Product Hunt arrives at your hosted app

### The two things are separate

| What | Where | Cost |
|------|-------|------|
| **Host** the app | Railway / Fly.io / Supabase | ~$0–5/mo |
| **Launch** the app | Product Hunt | Free |

Product Hunt is the marketing moment, not the infrastructure. Hosting must be sorted first.

---

## Summary

- **Backend + DB:** Cannot use Cloudflare free tier — Workers are incompatible with LLM pipelines and persistent processes.
- **Frontend:** Cloudflare Pages is the right call and free forever.
- **MVP hosting cost:** ~$0–5/month (Supabase free DB + Railway ~$5 for FastAPI).
- **Product Hunt:** Free to launch, but only after the app is live and working.
