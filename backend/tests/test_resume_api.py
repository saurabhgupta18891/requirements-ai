"""/start → /resume through the real FastAPI app and the real graph (in-memory checkpointer).

Only the LLM, embeddings and database layers are mocked.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app as app_module
from test_review_node import hitl_graph
from test_pipeline_quality import ScriptedLLM

BODY = {
    "feature_requests": [{"title": "Auth", "description": "login and export"}],
    "product_context": {"product_name": "Acme"},
    "hitl_enabled": True,
}


@pytest.fixture
def api():
    with hitl_graph(ScriptedLLM()) as graph, \
         patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("tools.requirement_dedup.init_table"), \
         patch("workflow.build_app", return_value=graph), \
         patch.object(app_module, "write_run") as write_run, \
         patch.object(app_module, "get_run", side_effect=lambda tid, uid: {"thread_id": tid, "status": "interrupted"}), \
         TestClient(app_module.app) as client:
        client.write_run = write_run
        yield client


def start(api):
    r = api.post("/start", json=BODY)
    assert r.status_code == 200
    return r.json()


def test_start_pauses_and_returns_the_stories_to_review(api):
    body = start(api)
    assert body["status"] == "interrupted"
    assert body["pending_review"]["stage"] == "feature_to_story"
    assert [i["id"] for i in body["pending_review"]["items"]] == ["US-001", "US-002"]
    assert body["result"]["user_stories"] and not body["result"].get("tasks")
    assert "__interrupt__" not in body["result"]


def test_start_persists_the_paused_run_with_its_product_name(api):
    start(api)
    kwargs = api.write_run.call_args.kwargs
    assert kwargs["status"] == "interrupted" and kwargs["product_name"] == "Acme"


def test_resume_approved_flow_forward_rejected_are_held(api):
    tid = start(api)["thread_id"]
    r = api.post("/resume", json={"thread_id": tid, "decisions": [
        {"id": "US-001", "action": "approve"},
        {"id": "US-002", "action": "reject", "reason": "Too broad"}]})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "interrupted"                       # now paused on the task stage
    assert body["pending_review"]["stage"] == "story_to_task"
    assert {t["parent_ids"][0] for t in body["pending_review"]["items"]} == {"US-001"}
    rejected = body["result"]["rejected_requirements"]["user_stories"]
    assert [x["id"] for x in rejected] == ["US-002"] and rejected[0]["review_comment"] == "Too broad"
    # the run row is updated with the rejected items and the new status, keeping the product name
    kwargs = api.write_run.call_args.kwargs
    assert kwargs["status"] == "interrupted" and kwargs["product_name"] == "Acme"
    assert kwargs["result"]["rejected_requirements"]["user_stories"][0]["id"] == "US-002"


def test_resume_until_completed(api):
    tid = start(api)["thread_id"]
    last = None
    stages = []
    for _ in range(4):
        last = api.post("/resume", json={"thread_id": tid, "decisions": []}).json()
        stages.append((last["pending_review"] or {}).get("stage"))
    assert stages == ["story_to_task", "task_to_acceptance", "ac_to_testcase", None]
    assert last["status"] == "completed" and last["pending_review"] is None
    assert len(last["result"]["acceptance_criteria"]) == 2
    assert len(last["result"]["test_cases"]) == 2
    assert api.write_run.call_args.kwargs["status"] == "completed"


def test_invalid_decisions_return_422_and_leave_the_run_resumable(api):
    tid = start(api)["thread_id"]
    bad = api.post("/resume", json={"thread_id": tid, "decisions": [{"id": "US-001", "action": "reject"}]})
    assert bad.status_code == 422 and "reason is required" in bad.json()["detail"]
    unknown = api.post("/resume", json={"thread_id": tid, "decisions": [{"id": "ZZZ", "action": "approve"}]})
    assert unknown.status_code == 422
    ok = api.post("/resume", json={"thread_id": tid, "decisions": [{"id": "US-001", "action": "approve"}]})
    assert ok.status_code == 200                                   # still paused on the same review


def test_resume_of_a_run_that_is_not_waiting_returns_409(api):
    body = api.post("/start", json={**BODY, "hitl_enabled": False}).json()
    assert body["status"] == "completed"
    r = api.post("/resume", json={"thread_id": body["thread_id"], "decisions": []})
    assert r.status_code == 409


def test_resume_of_an_unknown_run_returns_409(api):
    assert api.post("/resume", json={"thread_id": "does-not-exist", "decisions": []}).status_code == 409


def test_run_detail_includes_pending_review_while_paused(api):
    tid = start(api)["thread_id"]
    stored = {"thread_id": tid, "status": "interrupted", "user_stories": []}
    with patch.object(app_module, "get_run", return_value=stored):
        detail = api.get(f"/runs/{tid}").json()
    assert detail["pending_review"]["stage"] == "feature_to_story"


def test_run_detail_has_no_pending_review_when_completed(api):
    with patch.object(app_module, "get_run", return_value={"thread_id": "t", "status": "completed"}):
        assert api.get("/runs/t").json()["pending_review"] is None


def test_review_audit_trail_endpoint(api):
    rows = [{"stage": "feature_to_story", "requirement_id": "US-001", "decision": "approved"}]
    with patch.object(app_module, "list_review_records", return_value=rows):
        assert api.get("/runs/t/reviews").json() == rows
