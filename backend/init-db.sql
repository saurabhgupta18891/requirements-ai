-- Phase 1: enable pgvector (required for embeddings in Phase 2+)
CREATE EXTENSION IF NOT EXISTS vector;

-- user_sessions is created by session_store.init_tables() at app startup.
-- LangGraph checkpoint tables are created by PostgresSaver.setup() at app startup.
-- This file only handles extensions and pre-schema setup.
