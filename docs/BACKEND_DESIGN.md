# Backend Design Specification

## Service Architecture

```
                    ┌──────────────────────────┐
   React UI ──────► │  RequirementsAI API       │  :8017
                    │  FastAPI + LangGraph      │
                    └────────┬─────────────────┘
                             │
              ┌──────────────┼──────────────────┐
              ▼              ▼                  ▼
        PostgreSQL        LiteLLM            Neo4j
       (checkpoints,      :4000             :7687
        sessions,        (aliases)          (graph)
        embeddings)
              │
              └──────────► Impact Analysis API  :8019
                            FastAPI (ordered stage pipeline)
                            ▼
                           Neo4j (read-only at runtime)
```

**Key principle**: RequirementsAI API and Impact Analysis API communicate only over HTTP + JWT. No shared code imports between them. Either service can be deployed, restarted, or scaled independently.

---

## LangGraph Pipeline

```
START
  │
  ▼  route_start (reads current_stage)
  │
  ├──► feature_to_story   ──► [guidelines_validate ──► guidelines_regenerate loop]
  │                            │
  │                            ▼
  │                        resolve_duplicates
  │                            │
  │                            ▼ (hitl_enabled?)
  │                        review (interrupt)   ──► impact_analysis (async, fail-open)
  │                            │
  ▼                            ▼
  ├──► story_to_task      ──► [same validate / review / impact path]
  │
  ▼
  ├──► task_to_acceptance ──► [same path]
  │
  ▼
  ├──► ac_to_testcase     ──► [same path]   (skipped when tc_enabled is false)
  │
  ▼
 END
```

**Adding a new stage**: create `agents/<name>.py` with `run(state) -> dict`, add one YAML block to `workflow_config.yml`. No changes to `workflow.py`.

---

## Data Models

### Requirement (Pydantic, stored in LangGraph state)

```python
class Requirement(BaseModel):
    id: str                        # FR-001, US-003, TASK-012
    level: RequirementLevel        # feature_request | user_story | task | acceptance_criteria | test_case
    title: str
    description: str
    rationale: Optional[str]
    priority: Optional[str]        # MUST | SHOULD | COULD | WONT (MoSCoW, normalised)
    acceptance_criteria: Optional[str]
    parent_ids: List[str]          # traceability up to parent level
    source_ids: List[str]          # original IDs if derived from corpus
    service: Optional[str]         # SaaS service this belongs to
    module: Optional[str]          # module within that service
    is_existing: bool = False      # matched against existing corpus
    is_moved: bool = False         # moved from another level by user
```

### WorkflowState (LangGraph TypedDict)

```python
class WorkflowState(TypedDict, total=False):
    # Stage outputs
    feature_requests:         Annotated[List[Requirement], last_value_reducer]
    user_stories:             Annotated[List[Requirement], last_value_reducer]
    tasks:                    Annotated[List[Requirement], last_value_reducer]
    acceptance_criteria:      Annotated[List[Requirement], last_value_reducer]

    # Dedup: items that already exist in corpus
    user_stories_existing:    Annotated[List[ExistingMatch], last_value_reducer]
    tasks_existing:           Annotated[List[ExistingMatch], last_value_reducer]

    # Context
    product_context:          Annotated[ProductContext, last_value_reducer]
    thread_id:                Annotated[Optional[str], last_value_reducer]

    # Controls (per-run, isolated per user)
    hitl_enabled:             Annotated[bool, last_value_reducer]
    tc_enabled:               Annotated[bool, last_value_reducer]
    ia_enabled:               Annotated[bool, last_value_reducer]
    model_alias:              Annotated[Optional[str], last_value_reducer]
    dedup_threshold:          Annotated[Optional[float], last_value_reducer]
    guidelines_compliance_threshold: Annotated[Optional[float], last_value_reducer]
    current_stage:            Annotated[str, last_value_reducer]

    # Review
    rejected_requirements:    Annotated[Optional[Dict], last_value_reducer]
    impact_edited_ids:        Annotated[Optional[List[str]], last_value_reducer]

    # Guidelines validation state
    guidelines_validation_loop_count:   Annotated[Dict[str, int], operator.or_]
    guidelines_validation_last_result:  Annotated[Dict[str, Any], operator.or_]

    # Extension bag for custom agents
    plugin_data:              Annotated[Dict[str, Any], operator.or_]
```

---

## API Contract

### Core Run Endpoints

**Start a new run**
```
POST /api/v1/runs
Content-Type: application/json

{
  "feature_requests": [
    {"title": "SSO login", "description": "...", "priority": "MUST"}
  ],
  "product_context": {
    "product_name": "MyApp",
    "tech_stack": "React, FastAPI, PostgreSQL",
    "primary_users": "B2B SaaS teams",
    "repositories": "github.com/org/api"
  },
  "hitl_enabled": true,
  "tc_enabled": true,
  "ia_enabled": true,
  "model_alias": "gpt-4.1",
  "start_stage": "feature_to_story"   // optional: resume from a specific stage
}

Response 200:
{
  "run_id": "uuid",
  "status": "interrupted",             // or "completed"
  "current_stage": "feature_to_story",
  "pending_review": [...],             // items awaiting HITL decision
  "state": { "user_stories": [...] }
}
```

**Resume after HITL review**
```
POST /api/v1/runs/:run_id/resume
Content-Type: application/json

{
  "decisions": [
    {"id": "US-001", "action": "approve"},
    {"id": "US-002", "action": "reject", "reason": "Too broad"},
    {"id": "US-003", "action": "edit",
     "edits": {"title": "New title", "description": "..."}}
  ],
  "model_alias": "gpt-4.1"            // optional: switch model mid-run
}

Response 200:
{
  "run_id": "uuid",
  "status": "interrupted" | "completed",
  "current_stage": "story_to_task",
  "pending_review": [...],
  "state": { ... }
}
```

**Get run state**
```
GET /api/v1/runs/:run_id

Response 200:
{
  "run_id": "uuid",
  "status": "completed",
  "current_stage": "done",
  "state": {
    "user_stories": [...],
    "tasks": [...],
    "acceptance_criteria": [...]
  }
}
```

**Get impact analysis results**
```
GET /api/v1/runs/:run_id/impact

Response 200:
{
  "impacted_tests": [...],
  "proposed_tests": [...],
  "risks": [...],
  "affected_services": [...]
}
```

**Export**
```
GET /api/v1/runs/:run_id/export?format=excel|json|markdown|jira_csv

Response: file download
```

### Session Endpoints

```
GET  /api/v1/sessions/:username        # get last saved session
POST /api/v1/sessions/:username        # save current session
     Body: { "run_id": "...", "ui_state": {...} }
```

### Config

```
GET /api/v1/config
Response: { "models": [...], "ia_enabled": true, "default_model": "gpt-4.1" }
```

---

## Database Schema

```sql
-- pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- LangGraph checkpoint tables (auto-created by PostgresSaver)
-- checkpoints(thread_id, checkpoint_ns, checkpoint_id, ...)
-- checkpoint_blobs(...)
-- checkpoint_writes(...)

-- User sessions
CREATE TABLE IF NOT EXISTS user_sessions (
    username    TEXT PRIMARY KEY,
    run_id      TEXT,
    ui_state    JSONB DEFAULT '{}',
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Requirement embeddings (for deduplication)
CREATE TABLE IF NOT EXISTS requirement_embeddings (
    id           TEXT PRIMARY KEY,
    level        TEXT NOT NULL,
    text_content TEXT NOT NULL,
    embedding    VECTOR(1536),
    metadata     JSONB DEFAULT '{}',
    created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON requirement_embeddings
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Corpus (approved requirements for dedup matching)
CREATE TABLE IF NOT EXISTS corpus (
    id           TEXT PRIMARY KEY,
    level        TEXT NOT NULL,
    title        TEXT NOT NULL,
    description  TEXT NOT NULL,
    embedding    VECTOR(1536),
    metadata     JSONB DEFAULT '{}',
    created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON corpus
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Impact Analysis results (written by IA service, read by RA)
CREATE TABLE IF NOT EXISTS impact_results (
    id          SERIAL PRIMARY KEY,
    run_id      TEXT NOT NULL,
    level       TEXT,
    result      JSONB NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON impact_results (run_id);

-- Review audit log
CREATE TABLE IF NOT EXISTS review_records (
    id          SERIAL PRIMARY KEY,
    run_id      TEXT NOT NULL,
    req_id      TEXT NOT NULL,
    action      TEXT NOT NULL,          -- approved | rejected | edited
    reason      TEXT,
    diff        JSONB,                  -- {field: [old, new]} for edits
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON review_records (run_id);
```

---

## Quality Layers

### Layer 1: Guidelines Validation Loop

After each generation stage (stories, tasks, ACs):
1. LLM scores each item against `requirements_rules.json` (0–100 per item)
2. If average score < threshold (default 90%) AND loops remaining:
   - `guidelines_regenerate` rewrites only the low-scoring items
   - Validation runs again
3. Loop exits when threshold met or `max_regeneration_loops` exhausted
4. Existing/corpus items are never re-scored

### Layer 2: Two-Step Deduplication

After generation, before review:
1. Embed each generated item (Azure OpenAI `text-embedding-3-small`)
2. Top-K cosine search against `corpus` and `requirement_embeddings` (K=5)
3. For candidates above `dedup_threshold` (default 0.85):
   - LLM verifier confirms: "same intent and scope?" → `DedupVerdict`
   - True duplicate: replace generated item with corpus item, combine `parent_ids`
   - False positive: keep as new
4. Graceful degradation: LLM verifier failure → embedding-only; embedding failure → keep as new

### Layer 3: Promotion Gate (structural check, no LLM)

For Task → Acceptance Criteria:
- Every task must have at least one AC
- No AC without a parent task
- Findings surfaced to reviewer in HITL mode; logged and continued in auto mode

### Layer 4: HITL Review

- `review` node calls LangGraph `interrupt(pending_items)`
- HTTP request returns pending items to UI
- User submits decisions via `POST /api/v1/runs/:id/resume`
- LangGraph `Command(resume=decisions)` continues from exact checkpoint
- Each decision logged to `review_records`

---

## Impact Analysis Service (Separate FastAPI, :8019)

Ordered stage pipeline — deterministic, not an agent:

```
InputRequirement(s)
  │
  ▼ SeedCollection
    (embed input → cosine search Neo4j → feature/use-case discovery)
  │
  ▼ RelevanceFilter
    (LLM gate: is this requirement actually relevant to the input?)
  │
  ▼ IntermediateDiscovery
    (traverse TRACES_TO edges in Neo4j for related requirements)
  │
  ▼ TestCollection
    (collect tests via VERIFIED_BY edges)
  │
  ▼ TestImpactFilter
    (LLM: re-run | modify | obsolete | no change)
  │
  ▼ Proposals + Risk (parallel)
    (propose new tests, score risk exposure)
  │
  ▼ BatchReport → stored in impact_results
```

**RA → IA communication:**
- RA mints an HS256 JWT (`sub=requirements_ai`, 60 min TTL)
- Background worker per `run_id` calls `POST /impact` on the IA service
- RA returns immediately (fail-open: IA failure never blocks generation)
- UI polls `GET /api/v1/runs/:id/impact`

---

## Neo4j Graph Schema (SaaS Domain)

**Nodes:**
- `(:Repository {name, url, language})`
- `(:Service {name, description})`
- `(:Module {name, path, service})`
- `(:Requirement {id, level, title, description, embedding})`
- `(:TestCase {id, name, type, status})`
- `(:TestStep {step_id, description, expected})`

**Relationships:**
- `(:Requirement)-[:TRACES_TO]->(:Requirement)` — hierarchy
- `(:Requirement)-[:VERIFIED_BY]->(:TestCase)` — test coverage
- `(:Service)-[:CONTAINS]->(:Module)` — service structure
- `(:Requirement)-[:BELONGS_TO]->(:Service)` — allocation
- `(:TestCase)-[:HAS_STEP]->(:TestStep)`
- `(:TestCase)-[:TESTS]->(:Module)` — code coverage

**Ingestion:** GitHub MCP → extract service/module structure → write to Neo4j (separate ingestion script, run on-demand)

---

## Configuration Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_HOST` | `localhost` | PostgreSQL host |
| `DB_PORT` | `5432` | PostgreSQL port |
| `DB_NAME` | `requirements_ai` | Database name |
| `LLM_DEFAULT_MODEL` | `gpt-4.1` | Default LLM alias |
| `LLM_ALLOWED_MODELS` | `gpt-4.1,gpt-4o,...` | Comma-separated allow list |
| `LITELLM_BASE_URL` | — | LiteLLM gateway (empty = direct) |
| `EMBEDDINGS_MODEL` | `text-embedding-3-small` | Embedding model |
| `EMBEDDINGS_DIM` | `1536` | Vector dimension |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j connection |
| `IA_SERVICE_ENABLED` | `true` | Enable Impact Analysis |
| `IA_SERVICE_URL` | `http://localhost:8019` | IA service URL |
| `IA_SERVICE_JWT_SECRET` | — | Shared secret (must match IA) |
| `DEDUP_SIMILARITY_THRESHOLD` | `0.85` | Embedding cutoff for dedup |
| `DEDUP_TOP_K` | `5` | Candidates per dedup search |
| `GUIDELINES_COMPLIANCE_THRESHOLD` | `90` | Min quality score (%) |
| `MAX_REGENERATION_LOOPS` | `3` | Max validate/regenerate cycles |
| `BATCH_SIZE` | `5` | Items per LLM call |
| `AUTH_ENABLED` | `false` | Enable authentication |
