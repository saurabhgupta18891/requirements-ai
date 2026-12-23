"""Full pipeline through the real LangGraph graph with a scripted LLM (no DB, no network)."""

import json
import re
from contextlib import ExitStack
from unittest.mock import patch

import pytest

from tools import requirement_dedup as rd
from tools.models import ProductContext, Requirement
from workflow import build_workflow

AGENT_MODULES = [
    "agents.feature_to_story",
    "agents.story_to_task",
    "agents.task_to_acceptance",
    "agents.ac_to_testcase",
    "agents.guidelines_validation",
    "agents.guidelines_regenerate",
    "agents.delta_requirement",
]


class ScriptedLLM:
    """Routes on the system prompt, like the real agents' prompts."""

    def __init__(self, bad_ids=(), always_bad=False, dup_verdict=True):
        self.bad_ids = set(bad_ids)  # ids scored low until rewritten
        self.always_bad = always_bad
        self.dup_verdict = dup_verdict
        self.rewritten = set()
        self.calls = []

    def call(self, system, user, **kw):
        self.calls.append(system.split("\n")[0])
        if "product manager" in system:
            return json.dumps([
                {"id": "x", "level": "user_story", "title": "Login", "description": "As a user, I want login, so that I enter",
                 "priority": "MUST", "parent_ids": ["FR-001"]},
                {"id": "x", "level": "user_story", "title": "Export", "description": "As a user, I want export, so that I share",
                 "priority": "SHOULD", "parent_ids": ["FR-001"]},
            ])
        if "software engineer" in system:
            ids = re.findall(r"^\[(US-\d+)\]", user, re.M)
            return json.dumps([{"id": "x", "level": "task", "title": f"Do {i}", "description": f"impl {i}",
                                "priority": "MUST", "parent_ids": [i]} for i in ids])
        if "QA lead" in system:
            ids = re.findall(r"^\[(TASK-\d+)\]", user, re.M)
            return json.dumps([{"id": "x", "level": "acceptance_criteria", "title": f"AC {i}",
                                "description": "Given a, When b, Then c", "priority": "MUST", "parent_ids": [i]}
                               for i in ids])
        if "designing test cases" in system:
            ids = re.findall(r"^\[(AC-\d+)\]", user, re.M)
            return json.dumps([{"id": "x", "level": "test_case", "title": f"Verify {i}", "description": f"checks {i}",
                                "test_type": "functional", "preconditions": "user exists",
                                "steps": [{"action": "do it", "expected": "it happens"}],
                                "expected_result": "200 OK", "parent_ids": [i]} for i in ids])
        if "quality reviewer" in system:
            ids = re.findall(r"^\[([A-Z]+-\d+)\]", user, re.M)
            return json.dumps([
                {"id": i, "score": 20 if (self.always_bad or (i in self.bad_ids and i not in self.rewritten)) else 98,
                 "reason": "S3"} for i in ids
            ])
        if "requirements editor" in system:
            ids = re.findall(r"^\[([A-Z]+-\d+)\]", user, re.M)
            self.rewritten.update(ids)
            return json.dumps([{"id": i, "title": f"Improved {i}", "description": "As a user, I want it, so that it works"}
                               for i in ids])
        if "duplicates" in system:
            return json.dumps({"is_duplicate": self.dup_verdict, "confidence": 0.9, "reason": "same"})
        raise AssertionError(f"unexpected prompt: {system[:60]}")


def run_pipeline(llm, state_overrides=None, candidates=None):
    """Compile the real graph (no checkpointer) and run it with `llm` everywhere."""
    state = {
        "feature_requests": [Requirement(id="FR-001", level="feature_request", title="Auth", description="login/export")],
        "product_context": ProductContext(product_name="Acme"),
        "model_alias": "gpt-4.1",
        "dedup_enabled": True,
        "guidelines_enabled": True,
        "current_stage": "feature_to_story",
        "plugin_data": {},
        "guidelines_validation_loop_count": {},
        "guidelines_validation_last_result": {},
        **(state_overrides or {}),
    }
    with ExitStack() as stack:
        for mod in AGENT_MODULES:
            stack.enter_context(patch(f"{mod}.get_llm_client", return_value=llm))
        stack.enter_context(patch.object(rd, "embed_texts", side_effect=lambda t: [[0.0] for _ in t]))
        stack.enter_context(patch.object(rd, "find_candidates", side_effect=candidates or (lambda *a, **k: [])))
        graph = build_workflow().compile()
        return graph.invoke(state)


def test_pipeline_runs_all_stages_with_quality_checks_active():
    out = run_pipeline(ScriptedLLM())
    assert out["current_stage"] == "done"
    assert [s.id for s in out["user_stories"]] == ["US-001", "US-002"]
    assert len(out["tasks"]) == 2 and len(out["acceptance_criteria"]) == 2
    assert out["plugin_data"]["promotion_gate"]["passed"] is True
    # validation ran once per stage (everything scored 98 ≥ 90) and never regenerated
    assert set(out["guidelines_validation_last_result"]) == {"feature_to_story", "story_to_task", "task_to_acceptance"}
    assert out["guidelines_validation_loop_count"] == {}


def test_failing_item_is_regenerated_once_then_passes():
    llm = ScriptedLLM(bad_ids={"US-002"})
    out = run_pipeline(llm)
    titles = {s.id: s.title for s in out["user_stories"]}
    assert titles["US-002"] == "Improved US-002"
    assert titles["US-001"] == "Login"  # passing item untouched
    assert out["guidelines_validation_loop_count"] == {"feature_to_story": 1}
    assert out["guidelines_validation_last_result"]["feature_to_story"]["failing_ids"] == []
    assert out["current_stage"] == "done"


def test_validation_loop_terminates_at_max_regeneration_loops():
    llm = ScriptedLLM(always_bad=True)
    out = run_pipeline(llm, {"max_regeneration_loops": 2})
    # every stage looped exactly twice, then moved on despite still failing
    assert out["guidelines_validation_loop_count"] == {
        "feature_to_story": 2, "story_to_task": 2, "task_to_acceptance": 2,
    }
    assert out["guidelines_validation_last_result"]["feature_to_story"]["failing_ids"]
    assert out["current_stage"] == "done"
    assert len(out["acceptance_criteria"]) == 2


def test_guidelines_can_be_disabled_per_run():
    llm = ScriptedLLM(always_bad=True)
    out = run_pipeline(llm, {"guidelines_enabled": False})
    assert out["guidelines_validation_last_result"] == {}
    assert not any("quality reviewer" in c for c in llm.calls)
    assert out["current_stage"] == "done"


def test_seeded_corpus_match_is_flagged_and_removed():
    def candidates(vec, level, top_k):
        if level == "user_story":
            return [rd.Candidate(requirement_id="EX-US-001", title="Password login", description="d", similarity=0.97)]
        return []

    out = run_pipeline(ScriptedLLM(dup_verdict=True), candidates=candidates)
    # both generated stories matched the corpus → removed from output, recorded as existing
    assert out["user_stories"] == []
    assert [m.existing_id for m in out["user_stories_existing"]] == ["EX-US-001", "EX-US-001"]
    assert out["tasks"] == [] and out["acceptance_criteria"] == []
    assert out["current_stage"] == "done"


def test_llm_rejected_duplicate_is_kept():
    def candidates(vec, level, top_k):
        return [rd.Candidate(requirement_id="EX-1", title="t", description="d", similarity=0.99)] if level == "user_story" else []

    out = run_pipeline(ScriptedLLM(dup_verdict=False), candidates=candidates)
    assert len(out["user_stories"]) == 2
    assert out["user_stories_existing"] == []


def test_dedup_can_be_disabled_per_run():
    out = run_pipeline(
        ScriptedLLM(),
        {"dedup_enabled": False},
        candidates=lambda *a, **k: [rd.Candidate(requirement_id="EX", title="t", description="d", similarity=1.0)],
    )
    assert len(out["user_stories"]) == 2
