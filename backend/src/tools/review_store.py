"""Audit log of human review decisions (`review_records` table)."""

import json
import logging
from typing import Any, Dict, List, Optional

import psycopg2

from config import settings

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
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
"""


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


def write_review_records(
    thread_id: str,
    stage: str,
    records: List[Dict[str, Any]],
    reviewer: Optional[str] = None,
) -> int:
    """Insert one row per decision. Each record: requirement_id, decision, comment, edited_fields."""
    if not records:
        return 0
    with _conn() as conn:
        with conn.cursor() as cur:
            for r in records:
                cur.execute(
                    """
                    INSERT INTO review_records
                        (thread_id, stage, requirement_id, decision, comment, edited_fields, reviewer)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        thread_id,
                        stage,
                        r["requirement_id"],
                        r["decision"],
                        r.get("comment"),
                        json.dumps(r["edited_fields"]) if r.get("edited_fields") else None,
                        reviewer,
                    ),
                )
        conn.commit()
    return len(records)


def list_review_records(thread_id: str) -> List[Dict[str, Any]]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT stage, requirement_id, decision, comment, edited_fields, reviewer, created_at
                FROM review_records WHERE thread_id = %s ORDER BY id
                """,
                (thread_id,),
            )
            rows = cur.fetchall()
    return [
        {
            "stage": r[0], "requirement_id": r[1], "decision": r[2], "comment": r[3],
            "edited_fields": r[4], "reviewer": r[5],
            "created_at": r[6].isoformat() if r[6] else None,
        }
        for r in rows
    ]
