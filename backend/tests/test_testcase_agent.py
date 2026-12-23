"""Stage 4: acceptance criteria → test cases (model, agent, gating, quality chain, review)."""

import json
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from agents import ac_to_testcase, downstream_promotion, guidelines_regenerate, review
from tools.models import ProductContext, Requirement, TestStep
from test_pipeline_quality import ScriptedLLM, run_pipeline


def ac(i, priority="MUST", parent="TASK-001"):
    return Requirement(id=f"AC-{i:03d}", level="acceptance_criteria", title=f"AC {i}",
                       description="Given a, When b, Then c", priority=priority, parent_ids=[parent])


def tc(i, parent="AC-001", **kw):
    data = dict(id=f"TC-{i:03d}", level="test_case", title=f"Verify {i}", description="checks behaviour",
                test_type="functional", preconditions="user exists",
                steps=[{"action": "call it", "expected": "200"}], expected_result="200 OK", parent_ids=[parent])
    return Requirement(**{**data, **kw})


class FixedLLM:
    def __init__(self, payload):
        self.payload, self.calls = payload, []

    def call(self, system, user, **kw):
        self.calls.append((system, user))
        return json.dumps(self.payload)


# ── model ────────────────────────────────────────────────────────────────────

def test_steps_accept_plain_strings_and_drop_blanks():
    r = tc(1, steps=["open the page", "  ", "click save"])
    assert r.steps == [TestStep(action="open the page"), TestStep(action="click save")]
    assert tc(2, steps="a\nb").steps[1].action == "b"
    assert tc(3, steps=None).steps == []


def test_test_type_aliases_are_normalised():
    assert tc(1, test_type="Error").test_type == "negative"
    assert tc(2, test_type="boundary").test_type == "edge"
    assert tc(3, test_type="positive").test_type == "functional"
    with pytest.raises(ValidationError):
        tc(4, test_type="load")


def test_other_levels_are_unaffected_by_the_new_fields():
    r = ac(1)
    assert r.steps == [] and r.test_type is None and r.expected_result is None


# ── agent ────────────────────────────────────────────────────────────────────

def agent_state(**kw):
    return {
        "user_stories": [Requirement(id="US-001", level="user_story", title="Login story", description="d")],
        "tasks": [Requirement(id="TASK-001", level="task", title="Add login endpoint", description="d", parent_ids=["US-001"])],
        "acceptance_criteria": [ac(1), ac(2, priority="SHOULD")],
        "product_context": ProductContext(product_name="Acme"),
        "model_alias": "gpt-4.1",
        **kw,
    }


def run_agent(llm, state):
    with patch.object(ac_to_testcase, "get_llm_client", return_value=llm):
        return ac_to_testcase.run(state)


def test_generates_numbered_test_cases_linked_to_their_criterion():
    llm = FixedLLM([
        {"id": "x", "title": "Valid login", "description": "d", "test_type": "functional", "steps": ["post creds"],
         "expected_result": "200", "parent_ids": ["AC-001"]},
        {"id": "x", "title": "Bad password", "description": "d", "test_type": "negative",
         "steps": [{"action": "post bad creds", "expected": "401"}], "expected_result": "401", "parent_ids": ["AC-002"]},
    ])
    out = run_agent(llm, agent_state())["test_cases"]
    assert [t.id for t in out] == ["TC-001", "TC-002"]
    assert all(t.level == "test_case" for t in out)
    assert [t.parent_ids for t in out] == [["AC-001"], ["AC-002"]]
    assert out[0].priority == "MUST" and out[1].priority == "SHOULD"       # inherited from the criterion


def test_prompt_gives_parent_task_and_story_as_context():
    llm = FixedLLM([])
    run_agent(llm, agent_state())
    user = llm.calls[0][1]
    assert "[AC-001]" in user and "Task [TASK-001]: Add login endpoint" in user and "Story [US-001]: Login story" in user


def test_items_that_trace_to_no_known_criterion_are_dropped():
    llm = FixedLLM([
        {"title": "orphan", "description": "d", "parent_ids": ["AC-999"]},
        {"title": "no parent", "description": "d"},
        {"title": "ok", "description": "d", "parent_ids": ["AC-001", "AC-999"]},
    ])
    out = run_agent(llm, agent_state())["test_cases"]
    assert [(t.id, t.parent_ids) for t in out] == [("TC-001", ["AC-001"])]


def test_malformed_items_are_skipped_without_losing_the_rest():
    llm = FixedLLM([
        {"title": "bad type", "description": "d", "test_type": "load", "parent_ids": ["AC-001"]},
        {"title": "good", "description": "d", "parent_ids": ["AC-001"]},
    ])
    out = run_agent(llm, agent_state())["test_cases"]
    assert [(t.id, t.title) for t in out] == [("TC-001", "good")]


def test_no_acceptance_criteria_returns_nothing_and_does_not_call_the_llm():
    llm = FixedLLM([])
    out = run_agent(llm, agent_state(acceptance_criteria=[]))
    assert out["test_cases"] == [] and llm.calls == []


def test_a_failing_batch_does_not_raise():
    class Boom:
        def call(self, *a, **k):
            raise RuntimeError("llm down")

    assert run_agent(Boom(), agent_state())["test_cases"] == []


def test_batches_only_accept_criteria_from_their_own_batch():
    with patch.object(ac_to_testcase.settings, "batch_size", 1):
        llm = FixedLLM([{"title": "t", "description": "d", "parent_ids": ["AC-002"]}])
        out = run_agent(llm, agent_state())["test_cases"]
    assert len(llm.calls) == 2
    assert [t.parent_ids for t in out] == [["AC-002"]]          # AC-002's own batch only; the stray id in batch 1 is dropped


# ── pipeline wiring ──────────────────────────────────────────────────────────

def test_pipeline_generates_test_cases_when_enabled():
    out = run_pipeline(ScriptedLLM(), {"tc_enabled": True})
    assert len(out["test_cases"]) == 2
    assert [t.parent_ids for t in out["test_cases"]] == [[a.id] for a in out["acceptance_criteria"]]
    assert "ac_to_testcase" in out["guidelines_validation_last_result"]       # quality chain ran on the new stage
    assert out["plugin_data"]["promotion_gate"]["passed"] is True


@pytest.mark.parametrize("overrides", [{}, {"tc_enabled": False}])
def test_pipeline_skips_test_cases_unless_enabled(overrides):
    out = run_pipeline(ScriptedLLM(), overrides)
    assert not out.get("test_cases")
    assert len(out["acceptance_criteria"]) == 2 and out["current_stage"] == "done"


def test_failing_test_case_is_regenerated():
    llm = ScriptedLLM(bad_ids={"TC-002"})
    out = run_pipeline(llm, {"tc_enabled": True})
    assert out["guidelines_validation_loop_count"] == {"ac_to_testcase": 1}
    assert {t.id: t.title for t in out["test_cases"]}["TC-002"] == "Improved TC-002"


def test_duplicate_test_cases_are_dropped_and_recorded():
    from tools.requirement_dedup import Candidate
    def candidates(vec, level, top_k):
        return [Candidate(requirement_id="EX-TC-1", title="Existing", description="x", similarity=0.95)] if level == "test_case" else []
    out = run_pipeline(ScriptedLLM(), {"tc_enabled": True}, candidates=candidates)
    assert out["test_cases"] == []
    assert len(out["test_cases_existing"]) == 2 and out["test_cases_existing"][0].level == "test_case"


# ── regeneration keeps test-case fields ──────────────────────────────────────

def test_rewrites_can_change_steps_and_expected_result():
    item = tc(1)
    merged = guidelines_regenerate.merge_rewrites([item], [{
        "id": "TC-001", "steps": [{"action": "new", "expected": "ok"}], "expected_result": "201 Created",
        "parent_ids": ["AC-777"], "level": "task",           # identity and traceability stay as generated
    }])[0]
    assert merged.steps == [TestStep(action="new", expected="ok")] and merged.expected_result == "201 Created"
    assert merged.parent_ids == ["AC-001"] and merged.level == "test_case"


# ── promotion gate ───────────────────────────────────────────────────────────

def rules(vs):
    return {(v["rule"], v["id"]) for v in vs}


def test_gate_flags_criteria_without_test_cases_and_incomplete_cases():
    violations = downstream_promotion.check_structure([], [], [ac(1), ac(2)], [tc(1, steps=[], expected_result=None)])
    assert rules(violations) == {("ac_has_test_case", "AC-002"), ("tc_has_steps", "TC-001"), ("tc_has_expected_result", "TC-001")}


def test_gate_flags_steps_without_an_expected_result():
    case = tc(1, steps=[{"action": "a", "expected": "ok"}, {"action": "b", "expected": " "}, "c"])
    violations = downstream_promotion.check_structure([], [], [ac(1)], [case])
    assert [v["message"] for v in violations if v["rule"] == "tc_steps_have_expected"] == [
        "Step 2 has no expected result", "Step 3 has no expected result"]


def test_prompt_demands_test_data_and_an_expected_result_on_every_step():
    prompt = ac_to_testcase.SYSTEM_PROMPT
    assert "EVERY step has an \"expected\" result" in prompt
    assert "actual test data" in prompt and "response is received" in prompt


def test_gate_flags_test_case_with_unknown_parent():
    violations = downstream_promotion.check_structure([], [], [ac(1)], [tc(1, parent="AC-009")])
    assert ("tc_parent_exists", "TC-001") in rules(violations)


def test_gate_is_silent_without_test_cases():
    assert downstream_promotion.check_structure([], [], [ac(1)], []) == []


# ── review ───────────────────────────────────────────────────────────────────

def test_review_can_edit_steps_and_the_audit_diff_is_json_serialisable():
    decision = review.ReviewDecision(id="TC-001", action="edit", edits={
        "steps": [{"action": "post creds", "expected": "200"}, {"action": "read profile", "expected": "name shown"}],
        "expected_result": "profile returned"})
    kept, rejected, records = review.apply_decisions([tc(1)], [decision])
    assert [s.action for s in kept[0].steps] == ["post creds", "read profile"]
    assert kept[0].expected_result == "profile returned" and not rejected
    json.dumps(records)                                        # must not contain pydantic objects
    assert set(records[0]["edited_fields"]) == {"steps", "expected_result"}


def test_review_rejects_edits_to_unknown_test_fields_and_bad_types():
    with pytest.raises(review.ReviewError):
        review.validate_decisions(["TC-001"], [review.ReviewDecision(id="TC-001", action="edit", edits={"level": "task"})])
    with pytest.raises(review.ReviewError):
        review.apply_decisions([tc(1)], [review.ReviewDecision(id="TC-001", action="edit", edits={"test_type": "load"})])
