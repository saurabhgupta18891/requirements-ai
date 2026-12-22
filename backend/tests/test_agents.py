"""Basic unit tests for the agent modules."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from tools.models import Requirement, WorkflowState, ProductContext


def make_feature_request(id: str, title: str, description: str) -> Requirement:
    return Requirement(
        id=id,
        level="feature_request",
        title=title,
        description=description,
        priority="MUST",
    )


def test_requirement_model_priority_normalization():
    r = Requirement(id="FR-001", level="feature_request", title="T", description="D", priority="high")
    assert r.priority == "MUST"


def test_requirement_model_list_to_str():
    r = Requirement(id="FR-001", level="feature_request", title="T", description=["line1", "line2"])
    assert r.description == "line1\nline2"


def test_workflow_state_shape():
    state: WorkflowState = {
        "feature_requests": [make_feature_request("FR-001", "Login", "Users can log in")],
        "hitl_enabled": False,
        "current_stage": "feature_to_story",
        "plugin_data": {},
        "guidelines_validation_loop_count": {},
        "guidelines_validation_last_result": {},
    }
    assert state["current_stage"] == "feature_to_story"
    assert len(state["feature_requests"]) == 1


def make_task(id: str, title: str, description: str) -> Requirement:
    return Requirement(
        id=id,
        level="task",
        title=title,
        description=description,
        priority="MUST",
    )


def test_story_to_task_next_stage():
    """story_to_task must set current_stage to task_to_acceptance, not done."""
    from unittest.mock import MagicMock, patch
    import agents.story_to_task  # pre-import so patch can resolve the target

    with patch("agents.story_to_task.get_llm_client") as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.call.return_value = '[{"id":"TASK-001","level":"task","title":"Impl","description":"desc","rationale":"r","priority":"MUST","parent_ids":["US-001"]}]'
        mock_llm_factory.return_value = mock_llm
        result = agents.story_to_task.run({
            "user_stories": [make_feature_request("US-001", "Login story", "As a user")],
            "model_alias": "gpt-4.1",
        })

    assert result["current_stage"] == "task_to_acceptance"


def test_task_to_acceptance_empty_input():
    """No tasks → empty list, current_stage set to done."""
    import agents.task_to_acceptance
    result = agents.task_to_acceptance.run({"tasks": [], "model_alias": "gpt-4.1"})
    assert result["acceptance_criteria"] == []
    assert result["current_stage"] == "done"


def test_task_to_acceptance_with_mock_llm():
    """task_to_acceptance parses LLM JSON and returns Requirement objects."""
    from unittest.mock import MagicMock, patch
    import agents.task_to_acceptance  # pre-import so patch can resolve the target

    with patch("agents.task_to_acceptance.get_llm_client") as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.call.return_value = '[{"id":"AC-001","level":"acceptance_criteria","title":"Login returns 200","description":"Given valid creds, When POST /login, Then 200 OK","rationale":"core path","priority":"MUST","parent_ids":["TASK-001"]}]'
        mock_llm_factory.return_value = mock_llm
        result = agents.task_to_acceptance.run({
            "tasks": [make_task("TASK-001", "Implement login", "POST /auth/login")],
            "model_alias": "gpt-4.1",
        })

    assert len(result["acceptance_criteria"]) == 1
    assert result["acceptance_criteria"][0].id == "AC-001"
    assert result["acceptance_criteria"][0].level == "acceptance_criteria"
    assert result["current_stage"] == "done"
