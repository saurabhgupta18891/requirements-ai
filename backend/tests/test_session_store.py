"""Session store — DB connection is mocked, SQL and params are asserted."""

import json
from unittest.mock import MagicMock, patch

from tools import session_store


def _fake_conn(fetchone=None):
    cur = MagicMock()
    cur.fetchone.return_value = fetchone
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cur
    return conn, cur


def test_write_session_upserts_with_json_ui_state():
    conn, cur = _fake_conn()
    with patch.object(session_store, "_conn", return_value=conn):
        session_store.write_session("alice", "thread-1", {"tab": "tasks"})

    sql, params = cur.execute.call_args.args
    assert "INSERT INTO user_sessions" in sql
    assert "ON CONFLICT (username) DO UPDATE" in sql
    assert params[0] == "alice"
    assert params[1] == "thread-1"
    assert json.loads(params[2]) == {"tab": "tasks"}
    conn.commit.assert_called_once()


def test_get_last_session_returns_none_when_missing():
    conn, _ = _fake_conn(fetchone=None)
    with patch.object(session_store, "_conn", return_value=conn):
        assert session_store.get_last_session("nobody") is None


def test_get_last_session_returns_thread_and_ui_state():
    conn, cur = _fake_conn(fetchone=("thread-1", {"tab": "tasks"}))
    with patch.object(session_store, "_conn", return_value=conn):
        out = session_store.get_last_session("alice")

    assert out == {"thread_id": "thread-1", "ui_state": {"tab": "tasks"}}
    assert cur.execute.call_args.args[1] == ("alice",)


def test_delete_session_issues_delete_and_commits():
    conn, cur = _fake_conn()
    with patch.object(session_store, "_conn", return_value=conn):
        session_store.delete_session("alice")

    sql, params = cur.execute.call_args.args
    assert sql.startswith("DELETE FROM user_sessions")
    assert params == ("alice",)
    conn.commit.assert_called_once()


def test_init_tables_creates_table():
    conn, cur = _fake_conn()
    with patch.object(session_store, "_conn", return_value=conn):
        session_store.init_tables()
    assert "CREATE TABLE IF NOT EXISTS user_sessions" in cur.execute.call_args.args[0]
