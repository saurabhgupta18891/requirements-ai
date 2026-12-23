"""Simple PostgreSQL-backed session store."""

import json
import logging
import psycopg2
from typing import Any, Dict, Optional

from config import settings

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_sessions (
    username    TEXT PRIMARY KEY,
    thread_id   TEXT,
    ui_state    JSONB,
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);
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


def init_tables() -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)
        conn.commit()


def write_session(username: str, thread_id: str, ui_state: Dict[str, Any]) -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_sessions (username, thread_id, ui_state)
                VALUES (%s, %s, %s)
                ON CONFLICT (username) DO UPDATE
                SET thread_id = EXCLUDED.thread_id,
                    ui_state  = EXCLUDED.ui_state,
                    updated_at = NOW()
                """,
                (username, thread_id, json.dumps(ui_state)),
            )
        conn.commit()


def get_last_session(username: str) -> Optional[Dict[str, Any]]:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT thread_id, ui_state FROM user_sessions WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
    if not row:
        return None
    return {"thread_id": row[0], "ui_state": row[1]}


def delete_session(username: str) -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM user_sessions WHERE username = %s", (username,))
        conn.commit()
