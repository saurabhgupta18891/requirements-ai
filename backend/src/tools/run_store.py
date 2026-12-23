"""PostgreSQL-backed store for completed pipeline runs."""

import json
import logging
from typing import Any, Dict, List, Optional

import psycopg2

from config import settings
from tools.auth import LOCAL_USER_ID

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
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
-- Dedup matches ({"user_stories_existing": [...], "tasks_existing": [...], ...}) so the UI can
-- show which generated items were dropped as duplicates of existing requirements.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS existing_matches JSONB NOT NULL DEFAULT '{}';
-- Items a human rejected in review, keyed by stage output ({"user_stories": [...]}); held back from later stages.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS rejected_requirements JSONB NOT NULL DEFAULT '{}';
-- Owner (Clerk user id). NULL = created before accounts existed; treated as the local user.
ALTER TABLE runs ADD COLUMN IF NOT EXISTS user_id TEXT;
CREATE INDEX IF NOT EXISTS runs_user_idx ON runs (user_id, created_at DESC);
-- Stage 4 output (test cases generated from the acceptance criteria).
ALTER TABLE runs ADD COLUMN IF NOT EXISTS test_cases JSONB NOT NULL DEFAULT '[]';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS tc_count INTEGER NOT NULL DEFAULT 0;
"""

# State keys holding ExistingMatch lists, one per stage.
EXISTING_KEYS = ("user_stories_existing", "tasks_existing", "acceptance_criteria_existing", "test_cases_existing")


def extract_existing_matches(result: Dict[str, Any]) -> Dict[str, Any]:
    """Non-empty dedup match lists from a serialized run result."""
    return {k: result[k] for k in EXISTING_KEYS if result.get(k)}


def _conn():
    return psycopg2.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        sslmode=settings.db_sslmode,
    )


def init_table() -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)
        conn.commit()


def write_run(
    thread_id: str,
    status: str,
    result: Dict[str, Any],
    product_name: Optional[str] = None,
    model_alias: Optional[str] = None,
    duration_ms: Optional[int] = None,
    user_id: str = LOCAL_USER_ID,
) -> None:
    feature_requests = result.get("feature_requests") or []
    user_stories = result.get("user_stories") or []
    tasks = result.get("tasks") or []
    acceptance_criteria = result.get("acceptance_criteria") or []
    test_cases = result.get("test_cases") or []

    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO runs (
                    thread_id, status, product_name, model_alias,
                    feature_requests, user_stories, tasks, acceptance_criteria,
                    stories_count, tasks_count, ac_count, duration_ms, existing_matches,
                    rejected_requirements, test_cases, tc_count, user_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (thread_id) DO UPDATE SET
                    status              = EXCLUDED.status,
                    product_name        = EXCLUDED.product_name,
                    user_stories        = EXCLUDED.user_stories,
                    tasks               = EXCLUDED.tasks,
                    acceptance_criteria = EXCLUDED.acceptance_criteria,
                    existing_matches    = EXCLUDED.existing_matches,
                    rejected_requirements = EXCLUDED.rejected_requirements,
                    stories_count       = EXCLUDED.stories_count,
                    tasks_count         = EXCLUDED.tasks_count,
                    ac_count            = EXCLUDED.ac_count,
                    test_cases          = EXCLUDED.test_cases,
                    tc_count            = EXCLUDED.tc_count,
                    -- a resumed run adds the time spent after review to the time before it
                    duration_ms         = COALESCE(runs.duration_ms, 0) + COALESCE(EXCLUDED.duration_ms, 0)
                """,
                (
                    thread_id,
                    status,
                    product_name,
                    model_alias,
                    json.dumps(feature_requests),
                    json.dumps(user_stories),
                    json.dumps(tasks),
                    json.dumps(acceptance_criteria),
                    len(user_stories),
                    len(tasks),
                    len(acceptance_criteria),
                    duration_ms,
                    json.dumps(extract_existing_matches(result)),
                    json.dumps(result.get("rejected_requirements") or {}),
                    json.dumps(test_cases),
                    len(test_cases),
                    user_id,  # not updated on conflict: a run never changes owner
                ),
            )
        conn.commit()
    logger.info(
        "run_store | saved run %s — %d stories, %d tasks, %d AC, %d test cases",
        thread_id,
        len(user_stories),
        len(tasks),
        len(acceptance_criteria),
        len(test_cases),
    )


def list_runs(user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT thread_id, created_at, status, product_name, model_alias,
                       stories_count, tasks_count, ac_count, duration_ms, tc_count
                FROM runs
                WHERE COALESCE(user_id, %s) = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (LOCAL_USER_ID, user_id, limit),
            )
            rows = cur.fetchall()
    return [
        {
            "thread_id": r[0],
            "created_at": r[1].isoformat() if r[1] else None,
            "status": r[2],
            "product_name": r[3],
            "model_alias": r[4],
            "stories_count": r[5],
            "tasks_count": r[6],
            "ac_count": r[7],
            "duration_ms": r[8],
            "tc_count": r[9],
        }
        for r in rows
    ]


def get_run(thread_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """The run, or None when it does not exist *or belongs to someone else*."""
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT thread_id, created_at, status, product_name, model_alias,
                       feature_requests, user_stories, tasks, acceptance_criteria,
                       stories_count, tasks_count, ac_count, duration_ms, existing_matches,
                       rejected_requirements, test_cases, tc_count
                FROM runs WHERE thread_id = %s AND COALESCE(user_id, %s) = %s
                """,
                (thread_id, LOCAL_USER_ID, user_id),
            )
            row = cur.fetchone()
    if not row:
        return None
    return {
        "thread_id": row[0],
        "created_at": row[1].isoformat() if row[1] else None,
        "status": row[2],
        "product_name": row[3],
        "model_alias": row[4],
        "feature_requests": row[5],
        "user_stories": row[6],
        "tasks": row[7],
        "acceptance_criteria": row[8],
        "stories_count": row[9],
        "tasks_count": row[10],
        "ac_count": row[11],
        "duration_ms": row[12],
        "existing_matches": row[13] or {},
        "rejected_requirements": row[14] or {},
        "test_cases": row[15] or [],
        "tc_count": row[16],
    }
