-- Phase 1: enable pgvector (required for embeddings in Phase 2+)
CREATE EXTENSION IF NOT EXISTS vector;

-- user_sessions and runs are created by their store modules at app startup.
-- LangGraph checkpoint tables are created by PostgresSaver.setup() at app startup.
-- This file only handles extensions and pre-schema setup.

-- runs table (also created at startup, here for reference / manual recovery)
CREATE TABLE IF NOT EXISTS runs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id           TEXT UNIQUE NOT NULL,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    status              TEXT NOT NULL DEFAULT 'completed',
    product_name        TEXT,
    model_alias         TEXT,
    feature_requests    JSONB NOT NULL DEFAULT '[]',
    user_stories        JSONB NOT NULL DEFAULT '[]',
    tasks               JSONB NOT NULL DEFAULT '[]',
    acceptance_criteria JSONB NOT NULL DEFAULT '[]',
    stories_count       INTEGER NOT NULL DEFAULT 0,
    tasks_count         INTEGER NOT NULL DEFAULT 0,
    ac_count            INTEGER NOT NULL DEFAULT 0,
    duration_ms         INTEGER
);
ALTER TABLE runs ADD COLUMN IF NOT EXISTS existing_matches JSONB NOT NULL DEFAULT '{}';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS rejected_requirements JSONB NOT NULL DEFAULT '{}';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS test_cases JSONB NOT NULL DEFAULT '[]';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS tc_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS user_id TEXT;
CREATE INDEX IF NOT EXISTS runs_user_idx ON runs (user_id, created_at DESC);

-- Phase 2: embeddings of existing requirements, used by two-step dedup.
-- source = 'corpus' for seeded sample/existing requirements.
-- Dimension must match EMBEDDINGS_DIM (1536 for text-embedding-3-small).
CREATE TABLE IF NOT EXISTS requirement_embeddings (
    id              BIGSERIAL PRIMARY KEY,
    requirement_id  TEXT NOT NULL,
    level           TEXT NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    source          TEXT NOT NULL DEFAULT 'corpus',
    embedding       vector(1536) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (source, level, requirement_id)
);
CREATE INDEX IF NOT EXISTS requirement_embeddings_level_idx
    ON requirement_embeddings (level);
CREATE INDEX IF NOT EXISTS requirement_embeddings_embedding_idx
    ON requirement_embeddings USING hnsw (embedding vector_cosine_ops);

-- Phase 4: one row per human review decision (HITL).
CREATE TABLE IF NOT EXISTS review_records (
    id              BIGSERIAL PRIMARY KEY,
    thread_id       TEXT NOT NULL,
    stage           TEXT NOT NULL,
    requirement_id  TEXT NOT NULL,
    decision        TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'edited')),
    comment         TEXT,
    edited_fields   JSONB,
    reviewer        TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS review_records_thread_idx ON review_records (thread_id);

-- Phase 7: run quota and subscriptions (also created by tools/usage.py and tools/billing.py at startup).
CREATE TABLE IF NOT EXISTS usage_events (
    thread_id   TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS usage_events_user_idx ON usage_events (user_id, created_at);

CREATE TABLE IF NOT EXISTS subscriptions (
    user_id                 TEXT PRIMARY KEY,
    plan                    TEXT NOT NULL DEFAULT 'free',
    status                  TEXT NOT NULL DEFAULT 'none',
    stripe_customer_id      TEXT,
    stripe_subscription_id  TEXT,
    current_period_end      TIMESTAMPTZ,
    last_event_at           BIGINT NOT NULL DEFAULT 0,
    updated_at              TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS subscriptions_customer_idx ON subscriptions (stripe_customer_id);
