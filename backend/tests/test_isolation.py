"""One user must never see or touch another user's runs; /start enforces the monthly quota."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import app as app_module
from auth_helpers import ISSUER, ORIGIN, FakeJwks, bearer, mint
from config import settings
from tools import auth, usage

RUNS = {
    "run-A": {"thread_id": "run-A", "owner": "user_A", "status": "completed", "product_name": "A's product",
              "user_stories": [{"id": "US-001", "title": "t", "description": "d"}]},
    "run-B": {"thread_id": "run-B", "owner": "user_B", "status": "completed", "product_name": "B's product"},
}


def fake_get_run(thread_id, user_id):
    run = RUNS.get(thread_id)
    return {k: v for k, v in run.items() if k != "owner"} if run and run["owner"] == user_id else None


def fake_list_runs(user_id, limit=50):
    return [{"thread_id": t} for t, r in RUNS.items() if r["owner"] == user_id]


@pytest.fixture
def workflow():
    wf = MagicMock()
    wf.invoke.return_value = {"user_stories": [], "tasks": [], "acceptance_criteria": [], "test_cases": [], "current_stage": "done"}
    wf.get_state.return_value = SimpleNamespace(next=(), tasks=())
    return wf


@pytest.fixture
def client(monkeypatch, workflow):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "clerk_issuer", ISSUER)
    monkeypatch.setattr(settings, "clerk_jwks_url", "https://clerk.test.example/jwks.json")
    monkeypatch.setattr(settings, "clerk_authorized_parties", ORIGIN)
    with patch.object(auth, "_jwks_client", return_value=FakeJwks()), \
         patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("tools.requirement_dedup.init_table"), \
         patch("workflow.build_app", return_value=workflow), \
         patch.object(app_module, "get_run", side_effect=fake_get_run), \
         patch.object(app_module, "list_runs", side_effect=fake_list_runs), \
         patch.object(app_module, "write_run") as write_run, \
         patch.object(usage, "reserve_run") as reserve, patch.object(usage, "release_run") as release, \
         TestClient(app_module.app) as c:
        c.write_run, c.reserve, c.release, c.workflow = write_run, reserve, release, workflow
        yield c


A = bearer(mint("user_A"))
B = bearer(mint("user_B"))
START = {"feature_requests": [{"title": "Login", "description": "log in"}], "product_context": {"product_name": "Acme"}}


# ── reading ──────────────────────────────────────────────────────────────────

def test_each_user_lists_only_their_own_runs(client):
    assert client.get("/runs", headers=A).json() == [{"thread_id": "run-A"}]
    assert client.get("/runs", headers=B).json() == [{"thread_id": "run-B"}]


def test_owner_can_read_the_run(client):
    r = client.get("/runs/run-A", headers=A)
    assert r.status_code == 200 and r.json()["product_name"] == "A's product"


@pytest.mark.parametrize("path", ["/runs/run-A", "/runs/run-A/export", "/runs/run-A/export?format=json", "/runs/run-A/reviews"])
def test_another_users_run_is_a_404_not_a_403(client, path):
    r = client.get(path, headers=B)
    assert r.status_code == 404
    assert r.json()["detail"] == "Run not found"                 # same answer as for a run that does not exist
    assert client.get(path.replace("run-A", "no-such-run"), headers=B).json() == r.json()


def test_owner_can_export_and_read_the_audit_trail(client):
    assert client.get("/runs/run-A/export?format=json", headers=A).status_code == 200
    with patch.object(app_module, "list_review_records", return_value=[]):
        assert client.get("/runs/run-A/reviews", headers=A).status_code == 200


def test_audit_trail_of_someone_elses_run_is_not_even_queried(client):
    with patch.object(app_module, "list_review_records") as lrr:
        assert client.get("/runs/run-A/reviews", headers=B).status_code == 404
    lrr.assert_not_called()


# ── writing ──────────────────────────────────────────────────────────────────

def test_resume_of_someone_elses_run_is_a_404_and_never_touches_the_graph(client):
    r = client.post("/resume", headers=B, json={"thread_id": "run-A", "decisions": []})
    assert r.status_code == 404
    client.workflow.invoke.assert_not_called()
    client.workflow.get_state.assert_not_called()


def test_resume_by_the_owner_gets_past_the_ownership_check(client):
    r = client.post("/resume", headers=A, json={"thread_id": "run-A", "decisions": []})
    assert r.status_code == 409                                    # not waiting for review: the check passed


def test_sessions_are_private_to_their_user(client):
    assert client.get("/session/user_A", headers=B).status_code == 404
    assert client.post("/session/user_A", headers=B, json={"thread_id": "t"}).status_code == 404
    with patch.object(app_module, "write_session") as ws:
        assert client.post("/session/user_A", headers=A, json={"thread_id": "t", "ui_state": {}}).status_code == 200
    ws.assert_called_once()


def test_new_runs_are_saved_under_the_caller(client):
    assert client.post("/start", headers=B, json=START).status_code == 200
    assert client.write_run.call_args.kwargs["user_id"] == "user_B"


# ── quota on /start ──────────────────────────────────────────────────────────

def test_start_reserves_a_slot_for_the_caller_before_running(client):
    assert client.post("/start", headers=A, json=START).status_code == 200
    user_id, thread_id = client.reserve.call_args.args
    assert user_id == "user_A" and thread_id
    client.release.assert_not_called()


def test_out_of_free_runs_returns_402_with_usage_and_never_runs_the_pipeline(client):
    snapshot = {"plan": "free", "used": 3, "limit": 3, "remaining": 0}
    client.reserve.side_effect = usage.LimitReached(snapshot)
    r = client.post("/start", headers=A, json=START)
    assert r.status_code == 402
    detail = r.json()["detail"]
    assert detail["code"] == "free_limit_reached" and detail["usage"] == snapshot and "Upgrade" in detail["message"]
    client.workflow.invoke.assert_not_called()
    client.write_run.assert_not_called()


def test_a_run_that_fails_to_start_gives_its_slot_back(client):
    client.workflow.invoke.side_effect = RuntimeError("llm down")
    with pytest.raises(RuntimeError):
        client.post("/start", headers=A, json=START)
    client.release.assert_called_once()
    assert client.release.call_args.args[0] == client.reserve.call_args.args[1]    # same thread id


def test_local_mode_is_not_metered(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    assert client.post("/start", json=START).status_code == 200
    client.reserve.assert_not_called()
