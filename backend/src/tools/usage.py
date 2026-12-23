"""Run quota: how many pipeline runs a user has started this month.

One row per started run in `usage_events` (a resume is not a new run), counted per calendar
month in UTC. The slot is reserved before the pipeline starts and released if it fails to
start, so concurrent starts cannot overshoot the free limit and failed runs are not charged.
Paid plans are unlimited. With auth switched off (local development) nothing is limited.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from config import settings
from tools import billing
from tools.db import connect

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS usage_events (
    thread_id   TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS usage_events_user_idx ON usage_events (user_id, created_at);
"""


class LimitReached(Exception):
    def __init__(self, usage: Dict[str, Any]):
        super().__init__("Free run limit reached")
        self.usage = usage


def init_table() -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)


def period_bounds(now: Optional[datetime] = None) -> Tuple[datetime, datetime]:
    """[start, end) of the calendar month containing `now`, in UTC."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, end


def _count(cur, user_id: str, start: datetime, end: datetime) -> int:
    cur.execute(
        "SELECT COUNT(*) FROM usage_events WHERE user_id = %s AND created_at >= %s AND created_at < %s",
        (user_id, start, end),
    )
    return cur.fetchone()[0]


def _snapshot(plan: str, used: int, start: datetime, end: datetime) -> Dict[str, Any]:
    limit = settings.free_runs_per_month if plan == "free" else None
    return {
        "plan": plan,
        "used": used,
        "limit": limit,
        "remaining": None if limit is None else max(limit - used, 0),
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
    }


def get_usage(user_id: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    start, end = period_bounds(now)
    plan = billing.effective_plan(billing.get_subscription(user_id))
    with connect() as conn:
        with conn.cursor() as cur:
            used = _count(cur, user_id, start, end)
    return _snapshot(plan, used, start, end)


def reserve_run(user_id: str, thread_id: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Count a new run against the user's quota; raise LimitReached when a free user is out of runs."""
    start, end = period_bounds(now)
    plan = billing.effective_plan(billing.get_subscription(user_id))
    with connect() as conn:
        with conn.cursor() as cur:
            # Serialise concurrent starts of the same user so the count below cannot go stale.
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (user_id,))
            used = _count(cur, user_id, start, end)
            if plan == "free" and used >= settings.free_runs_per_month:
                raise LimitReached(_snapshot(plan, used, start, end))
            cur.execute(
                "INSERT INTO usage_events (thread_id, user_id) VALUES (%s, %s) ON CONFLICT (thread_id) DO NOTHING",
                (thread_id, user_id),
            )
    return _snapshot(plan, used + 1, start, end)


def release_run(thread_id: str) -> None:
    """Give the slot back when a run failed to start."""
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM usage_events WHERE thread_id = %s", (thread_id,))
    except Exception:
        logger.exception("usage | could not release run %s", thread_id)
