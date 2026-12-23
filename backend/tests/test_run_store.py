"""Run store — DB connection is mocked; SQL params and returned shapes are asserted."""

import json
from unittest.mock import MagicMock, patch

from tools import run_store

MATCH = {
    "level": "user_story", "generated_id": "US-001", "generated_title": "Reset password",
    "generated_description": "d", "existing_id": "EX-US-002", "existing_title": "Password reset by email",
    "similarity": 0.89,
}


def _fake_conn(fetchone=None):
    cur = MagicMock()
    cur.fetchone.return_value = fetchone
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cur
    return conn, cur


def test_extract_existing_matches_keeps_only_non_empty_lists():
    result = {
        "user_stories_existing": [MATCH],
        "tasks_existing": [],
        "acceptance_criteria_existing": None,
        "user_stories": [{"id": "US-002"}],
    }
    assert run_store.extract_existing_matches(result) == {"user_stories_existing": [MATCH]}
    assert run_store.extract_existing_matches({}) == {}


def test_write_run_persists_existing_matches_as_json():
    conn, cur = _fake_conn()
    result = {"user_stories": [{"id": "US-002"}], "user_stories_existing": [MATCH]}
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.write_run("t-1", "completed", result, product_name="Acme")

    sql, params = cur.execute.call_args.args
    assert "existing_matches" in sql
    assert json.loads(params[-5]) == {"user_stories_existing": [MATCH]}
    assert json.loads(params[-4]) == {}                       # nothing rejected
    assert params[8] == 1  # stories_count counts kept items only, not the dropped duplicates


def test_write_run_without_duplicates_stores_empty_object():
    conn, cur = _fake_conn()
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.write_run("t-1", "completed", {"user_stories": []})
    assert json.loads(cur.execute.call_args.args[1][-5]) == {}


def test_get_run_returns_existing_matches():
    row = ("t-1", None, "completed", "Acme", "gpt-4.1", [], [], [], [], 0, 0, 0, 10,
           {"user_stories_existing": [MATCH]}, {"user_stories": [{"id": "US-009"}]}, [{"id": "TC-001"}], 1)
    conn, _ = _fake_conn(fetchone=row)
    with patch.object(run_store, "_conn", return_value=conn):
        run = run_store.get_run("t-1", "local")
    assert run["existing_matches"] == {"user_stories_existing": [MATCH]}
    assert run["rejected_requirements"] == {"user_stories": [{"id": "US-009"}]}
    assert run["test_cases"] == [{"id": "TC-001"}] and run["tc_count"] == 1


def test_get_run_defaults_existing_matches_for_old_rows():
    row = ("t-1", None, "completed", "Acme", None, [], [], [], [], 0, 0, 0, None, None, None, None, 0)
    conn, _ = _fake_conn(fetchone=row)
    with patch.object(run_store, "_conn", return_value=conn):
        run = run_store.get_run("t-1", "local")
    assert run["existing_matches"] == {} and run["rejected_requirements"] == {}


def test_get_run_missing_returns_none():
    conn, _ = _fake_conn(fetchone=None)
    with patch.object(run_store, "_conn", return_value=conn):
        assert run_store.get_run("nope", "local") is None


def test_init_table_adds_the_column_for_existing_databases():
    conn, cur = _fake_conn()
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.init_table()
    assert "ADD COLUMN IF NOT EXISTS existing_matches" in cur.execute.call_args.args[0]


def test_write_run_persists_rejected_requirements():
    conn, cur = _fake_conn()
    rejected = {"user_stories": [{"id": "US-002", "review_status": "rejected"}]}
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.write_run("t-1", "interrupted", {"rejected_requirements": rejected})
    assert json.loads(cur.execute.call_args.args[1][-4]) == rejected


def test_resumed_run_adds_duration_instead_of_overwriting():
    conn, cur = _fake_conn()
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.write_run("t-1", "completed", {}, duration_ms=500)
    assert "COALESCE(runs.duration_ms, 0) + COALESCE(EXCLUDED.duration_ms, 0)" in cur.execute.call_args.args[0]


def test_write_run_persists_test_cases_and_count():
    conn, cur = _fake_conn()
    tcs = [{"id": "TC-001", "steps": [{"action": "a", "expected": "b"}]}, {"id": "TC-002"}]
    with patch.object(run_store, "_conn", return_value=conn):
        run_store.write_run("t-1", "completed", {"test_cases": tcs})
    sql, params = cur.execute.call_args.args
    assert "test_cases" in sql and "tc_count" in sql
    assert json.loads(params[-3]) == tcs and params[-2] == 2
