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
