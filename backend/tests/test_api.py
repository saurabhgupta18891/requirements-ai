"""API tests — workflow and DB layers are mocked; no network, no database."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

import app as app_module
from tools.models import Requirement


def _story(id_: str) -> Requirement:
    return Requirement(id=id_, level="user_story", title="Story", description="As a user")


@pytest.fixture
def fake_workflow():
    wf = MagicMock()
    wf.invoke.return_value = {
        "user_stories": [_story("US-001"), _story("US-002")],
        "tasks": [],
        "acceptance_criteria": [],
        "current_stage": "done",
    }
    wf.get_state.return_value = SimpleNamespace(next=(), tasks=())  # finished, not paused
    return wf


@pytest.fixture
def client(fake_workflow):
    with patch.object(app_module, "init_tables"), \
         patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), \
         patch("tools.requirement_dedup.init_table"), \
         patch("workflow.build_app", return_value=fake_workflow), \
         patch.object(app_module, "write_run") as write_run:
        with TestClient(app_module.app) as c:
            c.write_run = write_run
            c.workflow = fake_workflow
            yield c


def test_health(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "RequirementsAI"}


def test_start_returns_stories_for_two_feature_requests(client):
    r = client.post(
        "/start",
        json={
            "feature_requests": [
                {"title": "Login", "description": "Users can log in"},
                {"title": "Export", "description": "Users can export data"},
            ],
            "product_context": {"product_name": "Acme"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "completed"
    assert body["current_stage"] == "done"
    assert body["thread_id"]
    assert [s["id"] for s in body["result"]["user_stories"]] == ["US-001", "US-002"]


def test_start_assigns_default_ids_and_level(client):
    client.post(
        "/start",
        json={"feature_requests": [
            {"title": "A", "description": "a"},
            {"title": "B", "description": "b"},
        ]},
    )
    state = client.workflow.invoke.call_args.args[0]
    assert [fr.id for fr in state["feature_requests"]] == ["FR-001", "FR-002"]
    assert all(fr.level == "feature_request" for fr in state["feature_requests"])
    assert state["current_stage"] == "feature_to_story"


def test_start_passes_options_into_state(client):
    client.post(
        "/start",
        json={
            "feature_requests": [{"title": "A", "description": "a"}],
            "hitl_enabled": True,
            "model_alias": "gpt-4o",
            "product_context": {"product_name": "Acme", "tech_stack": "Python"},
        },
    )
    state = client.workflow.invoke.call_args.args[0]
    assert state["hitl_enabled"] is True
    assert state["model_alias"] == "gpt-4o"
    assert state["product_context"].product_name == "Acme"
    config = client.workflow.invoke.call_args.kwargs["config"]
    assert config["configurable"]["thread_id"] == state["thread_id"]


def test_start_persists_run_with_product_name(client):
    client.post(
        "/start",
        json={
            "feature_requests": [{"title": "A", "description": "a"}],
            "product_context": {"product_name": "Acme"},
        },
    )
    kwargs = client.write_run.call_args.kwargs
    assert kwargs["product_name"] == "Acme"
    assert kwargs["status"] == "completed"
    assert kwargs["result"]["user_stories"][0]["id"] == "US-001"


def test_start_survives_persistence_failure(client):
    client.write_run.side_effect = RuntimeError("db down")
    r = client.post("/start", json={"feature_requests": [{"title": "A", "description": "a"}]})
    assert r.status_code == 200


def test_start_reports_interrupted_and_pending_items_when_paused_for_review(client):
    payload = {"stage": "feature_to_story", "state_key": "user_stories", "items": [{"id": "US-001"}]}
    client.workflow.invoke.return_value = {"current_stage": "story_to_task", "__interrupt__": ["x"]}
    client.workflow.get_state.return_value = SimpleNamespace(
        next=("review_feature_to_story",), tasks=[SimpleNamespace(interrupts=[SimpleNamespace(value=payload)])])
    r = client.post("/start", json={"feature_requests": [{"title": "A", "description": "a"}]})
    body = r.json()
    assert body["status"] == "interrupted"
    assert body["pending_review"] == payload
    assert "__interrupt__" not in body["result"]               # langgraph internals are not leaked


def test_start_requires_feature_requests(client):
    assert client.post("/start", json={}).status_code == 422


def test_start_rejects_malformed_feature_request(client):
    # Requirement needs title + description
    with pytest.raises(ValidationError):
        client.post("/start", json={"feature_requests": [{"title": "only title"}]})


def test_runs_list_and_detail(client):
    with patch.object(app_module, "list_runs", return_value=[{"thread_id": "t-1"}]) as lr:
        assert client.get("/runs?limit=5").json() == [{"thread_id": "t-1"}]
        lr.assert_called_once_with("local", limit=5)
    with patch.object(app_module, "get_run", return_value={"thread_id": "t-1"}):
        assert client.get("/runs/t-1").json() == {"thread_id": "t-1", "pending_review": None}
    with patch.object(app_module, "get_run", return_value=None):
        assert client.get("/runs/missing").status_code == 404


def test_session_endpoints(client):
    with patch.object(app_module, "get_last_session", return_value=None):
        assert client.get("/session/local").status_code == 404
    with patch.object(app_module, "write_session") as ws:
        r = client.post("/session/local", json={"thread_id": "t-1", "ui_state": {"a": 1}})
        assert r.json() == {"status": "saved"}
        ws.assert_called_once_with("local", "t-1", {"a": 1})
        # a session belongs to its owner: another username is not reachable
        assert client.post("/session/alice", json={}).status_code == 404
        assert client.get("/session/alice").status_code == 404


def test_config_endpoint(client):
    body = client.get("/config").json()
    assert set(body) == {"default_model", "allowed_models", "ia_enabled"}
    assert body["default_model"] in body["allowed_models"]
