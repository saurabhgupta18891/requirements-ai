# RequirementsAI

An agentic AI platform that transforms feature requests into a fully traced requirements hierarchy for SaaS engineering teams.

## What it does

| Input | Output |
|-------|--------|
| Feature requests (natural language) | User Stories |
| User Stories | Engineering Tasks |
| Tasks | Acceptance Criteria |
| Any change | Impact Analysis (affected services, tests) |

## Architecture

```
Feature Request
  └─ User Story           [feature_to_story agent]
       └─ Task            [story_to_task agent]
            └─ Impact     [impact_analysis agent → Neo4j graph]
                 └─ Test Cases (auto-generated)
```

**Tech stack:**
- **LangGraph** — stateful multi-step agent pipeline with PostgreSQL checkpoints (enables pause/resume at any stage)
- **FastAPI** — REST API
- **PostgreSQL + pgvector** — checkpoints, sessions, vector embeddings
- **Neo4j** — knowledge graph (codebase structure, service dependencies)
- **LiteLLM** — LLM gateway (model aliases, spend tracking)
- **React + TypeScript** — frontend (coming soon)

## Project Structure

```
requirements-ai/
├── backend/
│   ├── src/
│   │   ├── agents/              # One module per pipeline stage
│   │   │   ├── feature_to_story.py
│   │   │   └── story_to_task.py
│   │   ├── tools/               # Shared utilities
│   │   │   ├── models.py        # WorkflowState, Requirement data models
│   │   │   ├── llm.py           # LLM client factory
│   │   │   └── session_store.py # PostgreSQL session persistence
│   │   ├── app.py               # FastAPI entrypoint
│   │   ├── workflow.py          # LangGraph pipeline builder
│   │   ├── workflow_config.yml  # Declarative pipeline config (add stages here)
│   │   └── config.py            # Settings (env-backed)
│   ├── tests/
│   └── requirements.txt
└── frontend/                    # React app (coming soon)
```

## Quick Start

### 1. Prerequisites

- Python 3.13+
- PostgreSQL 16+ with pgvector extension
- Neo4j 5+ (optional for retrieval)

### 2. Backend setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# Configure environment
copy .env.example .env
# Edit .env with your DB credentials and LLM API keys

# Run the API
cd src
python app.py
```

API runs at `http://localhost:8017`

### 3. Run a test

```powershell
cd backend
$env:PYTHONPATH="$PWD\src"
python -m pytest tests/ -q
```

## API Reference

### POST `/start`

Start a new requirements decomposition run.

```json
{
  "feature_requests": [
    {
      "title": "User Authentication",
      "description": "Users should be able to sign up and log in with email/password",
      "priority": "MUST"
    }
  ],
  "product_context": {
    "product_name": "MyApp",
    "tech_stack": "React, FastAPI, PostgreSQL",
    "primary_users": "B2B SaaS customers"
  },
  "hitl_enabled": false,
  "model_alias": "gpt-4.1"
}
```

### POST `/resume`

Resume a paused (HITL) run after human review.

```json
{
  "thread_id": "uuid-of-paused-run",
  "decisions": [
    {"id": "US-001", "action": "approve"},
    {"id": "US-002", "action": "reject", "reason": "Too broad"}
  ]
}
```

## Adding a New Pipeline Stage

1. Create `backend/src/agents/your_stage.py` with a `run(state: WorkflowState) -> dict` function
2. Add an entry to `backend/src/workflow_config.yml`
3. That's it — no changes to `workflow.py`

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_HOST` | `localhost` | PostgreSQL host |
| `DB_NAME` | `requirements_ai` | Database name |
| `LLM_DEFAULT_MODEL` | `gpt-4.1` | Default LLM alias |
| `LITELLM_BASE_URL` | — | LiteLLM gateway URL (optional) |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j connection |
| `IA_SERVICE_ENABLED` | `true` | Enable Impact Analysis service |
| `DEDUP_SIMILARITY_THRESHOLD` | `0.85` | Embedding similarity cutoff |
| `GUIDELINES_COMPLIANCE_THRESHOLD` | `90` | Min quality score (%) |

## Roadmap

- [ ] Guidelines validation loop (LLM quality scoring + regeneration)
- [ ] Two-step deduplication (embedding + LLM verify)
- [ ] HITL review node with `interrupt()` + `/resume`
- [ ] GitHub MCP integration → Neo4j knowledge graph
- [ ] Impact Analysis service (separate FastAPI + Neo4j Graph-RAG)
- [ ] JIRA/Linear ticket generation
- [ ] React frontend
- [ ] Clerk auth + Stripe billing
