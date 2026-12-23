"""Monthly run quota: period maths and the reserve / release decisions."""

from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from config import settings
from tools import usage


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


# ── calendar month in UTC ────────────────────────────────────────────────────

@pytest.mark.parametrize("now, start, end", [
    (utc(2026, 12, 23, 10), utc(2026, 12, 1), utc(2027, 1, 1)),
    (utc(2026, 1, 1, 0, 0, 0), utc(2026, 1, 1), utc(2026, 2, 1)),
    (utc(2026, 1, 31, 23, 59, 59), utc(2026, 1, 1), utc(2026, 2, 1)),
    (utc(2026, 2, 28, 12), utc(2026, 2, 1), utc(2026, 3, 1)),
])
def test_period_is_the_utc_calendar_month(now, start, end):
    assert usage.period_bounds(now) == (start, end)


def test_period_converts_other_time_zones_to_utc():
    from datetime import timedelta
    plus_5 = timezone(timedelta(hours=5))
    late_in_new_york_month_start = datetime(2026, 3, 1, 2, 0, tzinfo=plus_5)      # still Feb 28 in UTC
    assert usage.period_bounds(late_in_new_york_month_start)[0] == utc(2026, 2, 1)


# ── reserve / release with a scripted database ───────────────────────────────

class FakeDb:
    """Scripts COUNT(*) and records the statements run."""

    def __init__(self, used):
        self.used = used
        self.statements = []
        cur = MagicMock()
        cur.execute.side_effect = lambda sql, params=None: self.statements.append((" ".join(sql.split()), params))
        cur.fetchone.side_effect = lambda: (self.used,)
        self.cursor = cur

    @contextmanager
    def connect(self):
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = self.cursor
        yield conn

    def inserted(self):
        return [p for s, p in self.statements if s.startswith("INSERT INTO usage_events")]


def reserve(db, plan, user="user_A", thread="t-1", now=None):
    now = now or utc(2026, 12, 10)
    sub = {"plan": plan, "status": "active"} if plan != "free" else None
    with patch.object(usage, "connect", db.connect), patch.object(usage.billing, "get_subscription", return_value=sub):
        return usage.reserve_run(user, thread, now)


@pytest.mark.parametrize("used", [0, 1, 2])
def test_free_user_under_the_limit_reserves_a_slot(used):
    db = FakeDb(used)
    snap = reserve(db, "free")
    assert db.inserted() == [("t-1", "user_A")]
    assert snap["used"] == used + 1 and snap["limit"] == 3 and snap["remaining"] == 3 - used - 1


def test_free_user_at_the_limit_is_refused_and_nothing_is_recorded():
    db = FakeDb(3)
    with pytest.raises(usage.LimitReached) as exc:
        reserve(db, "free")
    assert db.inserted() == []
    assert exc.value.usage["used"] == 3 and exc.value.usage["remaining"] == 0 and exc.value.usage["plan"] == "free"


def test_the_limit_follows_the_setting(monkeypatch):
    monkeypatch.setattr(settings, "free_runs_per_month", 5)
    reserve(FakeDb(4), "free")
    with pytest.raises(usage.LimitReached):
        reserve(FakeDb(5), "free")


@pytest.mark.parametrize("plan", ["individual", "team"])
def test_paid_users_are_never_limited_but_still_counted(plan):
    db = FakeDb(500)
    snap = reserve(db, plan)
    assert db.inserted() == [("t-1", "user_A")]
    assert snap["plan"] == plan and snap["limit"] is None and snap["remaining"] is None


def test_a_cancelled_subscription_goes_back_to_the_free_limit():
    sub = {"plan": "individual", "status": "canceled"}
    db = FakeDb(3)
    with patch.object(usage, "connect", db.connect), patch.object(usage.billing, "get_subscription", return_value=sub), \
         pytest.raises(usage.LimitReached):
        usage.reserve_run("user_A", "t-1", utc(2026, 12, 10))


def test_starts_of_one_user_are_serialised_with_an_advisory_lock():
    db = FakeDb(0)
    reserve(db, "free")
    statements = [s for s, _ in db.statements]
    assert statements[0].startswith("SELECT pg_advisory_xact_lock")
    assert statements.index(next(s for s in statements if s.startswith("SELECT COUNT"))) > 0


def test_the_count_is_scoped_to_the_user_and_the_month():
    db = FakeDb(0)
    reserve(db, "free", user="user_Z", now=utc(2026, 12, 10))
    (sql, params) = next((s, p) for s, p in db.statements if s.startswith("SELECT COUNT"))
    assert params == ("user_Z", utc(2026, 12, 1), utc(2027, 1, 1)) and "user_id = %s" in sql


def test_usage_snapshot_for_display():
    db = FakeDb(2)
    with patch.object(usage, "connect", db.connect), patch.object(usage.billing, "get_subscription", return_value=None):
        snap = usage.get_usage("user_A", utc(2026, 12, 10))
    assert snap == {"plan": "free", "used": 2, "limit": 3, "remaining": 1,
                    "period_start": "2026-12-01T00:00:00+00:00", "period_end": "2027-01-01T00:00:00+00:00"}


def test_release_deletes_the_reserved_slot():
    db = FakeDb(0)
    with patch.object(usage, "connect", db.connect):
        usage.release_run("t-1")
    assert db.statements == [("DELETE FROM usage_events WHERE thread_id = %s", ("t-1",))]


def test_release_never_raises():
    with patch.object(usage, "connect", side_effect=RuntimeError("db down")):
        usage.release_run("t-1")
