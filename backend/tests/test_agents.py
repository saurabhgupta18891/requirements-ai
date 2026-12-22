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
