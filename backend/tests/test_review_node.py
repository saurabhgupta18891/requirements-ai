"""HITL review node: decision validation/application, and pause/resume through the real graph."""

from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agents import review
from agents.review import ReviewDecision, ReviewError, apply_decisions, parse_decisions, validate_decisions
from test_pipeline_quality import AGENT_MODULES, ScriptedLLM
from tools import requirement_dedup as rd
from tools.models import ProductContext, Requirement
from workflow import build_workflow

STAGE = {"id": "feature_to_story", "state_output_key": "user_stories"}


def story(id_: str, title: str = "Login") -> Requirement:
    return Requirement(id=id_, level="user_story", title=title, description="As a user…",
                       priority="MUST", parent_ids=["FR-001"])


def decisions(*entries):
    return parse_decisions(list(entries))


# ── validation ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("entries,message", [
    ([{"id": "NOPE", "action": "approve"}], "unknown item 'NOPE'"),
    ([{"id": "US-001", "action": "approve"}, {"id": "US-001", "action": "reject", "reason": "x"}], "More than one decision"),
    ([{"id": "US-001", "action": "reject"}], "reason is required"),
    ([{"id": "US-001", "action": "reject", "reason": "   "}], "reason is required"),
    ([{"id": "US-001", "action": "edit"}], "No edits"),
    ([{"id": "US-001", "action": "edit", "edits": {"id": "HACK"}}], "not editable"),
    ([{"id": "US-001", "action": "edit", "edits": {"parent_ids": ["X"]}}], "not editable"),
])
def test_invalid_decisions_are_rejected(entries, message):
    with pytest.raises(ReviewError, match=message):
        validate_decisions(["US-001", "US-002"], decisions(*entries))


def test_unknown_action_is_rejected_at_parse_time():
    with pytest.raises(ReviewError, match="Invalid decision"):
        parse_decisions([{"id": "US-001", "action": "maybe"}])


# ── applying decisions ───────────────────────────────────────────────────────

def test_approve_reject_edit_and_default():
    items = [story("US-001"), story("US-002"), story("US-003", "Old"), story("US-004")]
    kept, rejected, records = apply_decisions(items, decisions(
        {"id": "US-001", "action": "approve"},
        {"id": "US-002", "action": "reject", "reason": "Too broad"},
        {"id": "US-003", "action": "edit", "edits": {"title": "New title", "priority": "high"}},
    ))
    assert [i.id for i in kept] == ["US-001", "US-003", "US-004"]
    assert [i.id for i in rejected] == ["US-002"]
    assert all(i.review_status == "approved" for i in kept)          # undecided US-004 defaults to approved
    assert rejected[0].review_status == "rejected" and rejected[0].review_comment == "Too broad"

    edited = {i.id: i for i in kept}["US-003"]
    assert edited.title == "New title" and edited.priority == "MUST"  # priority normalised by the model
    assert edited.parent_ids == ["FR-001"]                            # traceability untouched

    by_id = {r["requirement_id"]: r for r in records}
    assert set(by_id) == {"US-001", "US-002", "US-003"}               # only explicit decisions are logged
    assert by_id["US-001"]["decision"] == "approved"
    assert by_id["US-002"] == {"requirement_id": "US-002", "decision": "rejected", "comment": "Too broad"}
    assert by_id["US-003"]["decision"] == "edited"
    assert by_id["US-003"]["edited_fields"]["title"] == ["Old", "New title"]


def test_edit_that_changes_nothing_records_empty_diff():
    _, _, records = apply_decisions([story("US-001")], decisions(
        {"id": "US-001", "action": "edit", "edits": {"title": "Login"}}))
    assert records[0]["decision"] == "edited" and records[0]["edited_fields"] == {}


def test_originals_are_not_mutated():
    item = story("US-001")
    apply_decisions([item], decisions({"id": "US-001", "action": "edit", "edits": {"title": "Changed"}}))
    assert item.title == "Login" and item.review_status is None


# ── the node itself (interrupt patched) ──────────────────────────────────────

def run_node(state, resume):
    with patch.object(review, "interrupt", return_value=resume) as intr, \
         patch.object(review, "write_review_records") as write:
        out = review.run(state, STAGE)
    return out, intr, write


def test_node_pauses_with_items_and_applies_resume_value():
    state = {"user_stories": [story("US-001"), story("US-002")], "thread_id": "t-1"}
    out, intr, write = run_node(state, {"decisions": [
        {"id": "US-002", "action": "reject", "reason": "Out of scope"}]})

    payload = intr.call_args.args[0]
    assert payload["stage"] == "feature_to_story" and payload["state_key"] == "user_stories"
    assert [i["id"] for i in payload["items"]] == ["US-001", "US-002"]

    assert [i.id for i in out["user_stories"]] == ["US-001"]
    assert [i.id for i in out["rejected_requirements"]["user_stories"]] == ["US-002"]
    assert out["last_review_comment"] == "Out of scope"
    write.assert_called_once()
    assert write.call_args.args[:2] == ("t-1", "feature_to_story")


def test_node_does_nothing_without_items():
    out, intr, write = run_node({"user_stories": []}, {})
    assert out == {}
    intr.assert_not_called()
    write.assert_not_called()


def test_node_survives_audit_log_failure():
    with patch.object(review, "interrupt", return_value={"decisions": [{"id": "US-001", "action": "approve"}]}), \
         patch.object(review, "write_review_records", side_effect=RuntimeError("db down")):
        out = review.run({"user_stories": [story("US-001")], "thread_id": "t-1"}, STAGE)
    assert [i.id for i in out["user_stories"]] == ["US-001"]


def test_node_can_switch_model_and_clears_old_rejections_for_the_stage():
    state = {"user_stories": [story("US-001")], "rejected_requirements": {"user_stories": [story("OLD")], "tasks": ["keep"]}}
    out, _, _ = run_node(state, {"decisions": [], "model_alias": "gpt-4o"})
    assert out["model_alias"] == "gpt-4o"
    assert out["rejected_requirements"] == {"tasks": ["keep"]}


def test_node_with_empty_resume_approves_everything():
    out, _, _ = run_node({"user_stories": [story("US-001"), story("US-002")]}, None)
    assert [i.review_status for i in out["user_stories"]] == ["approved", "approved"]


# ── pause / resume through the real graph ────────────────────────────────────

@contextmanager
def hitl_graph(llm):
    with ExitStack() as stack:
        for mod in AGENT_MODULES:
            stack.enter_context(patch(f"{mod}.get_llm_client", return_value=llm))
        stack.enter_context(patch.object(rd, "embed_texts", side_effect=lambda t: [[0.0] for _ in t]))
        stack.enter_context(patch.object(rd, "find_candidates", return_value=[]))
        stack.enter_context(patch.object(review, "write_review_records"))
        yield build_workflow().compile(checkpointer=InMemorySaver())


def initial_state(hitl=True):
    return {
        "feature_requests": [Requirement(id="FR-001", level="feature_request", title="Auth", description="login/export")],
        "product_context": ProductContext(product_name="Acme"),
        "model_alias": "gpt-4.1", "thread_id": "t-1",
        "dedup_enabled": True, "guidelines_enabled": True, "hitl_enabled": hitl,
        "current_stage": "feature_to_story",
        "plugin_data": {}, "guidelines_validation_loop_count": {}, "guidelines_validation_last_result": {},
    }


CFG = {"configurable": {"thread_id": "t-1"}}


def pending(graph):
    snap = graph.get_state(CFG)
    return snap.next, [i.value for t in snap.tasks for i in t.interrupts]


def test_graph_pauses_after_first_stage_and_nothing_downstream_runs_yet():
    with hitl_graph(ScriptedLLM()) as graph:
        out = graph.invoke(initial_state(), CFG)
        nxt, interrupts = pending(graph)

    assert nxt == ("review_feature_to_story",)
    assert interrupts[0]["stage"] == "feature_to_story"
    assert [i["id"] for i in interrupts[0]["items"]] == ["US-001", "US-002"]
    assert "__interrupt__" in out
    assert not out.get("tasks")                       # tasks are not generated before review


def test_resume_flows_approved_forward_and_holds_rejected_back():
    with hitl_graph(ScriptedLLM()) as graph:
        graph.invoke(initial_state(), CFG)
        graph.invoke(Command(resume={"decisions": [
            {"id": "US-001", "action": "approve"},
            {"id": "US-002", "action": "reject", "reason": "Not needed"},
        ]}), CFG)
        nxt, interrupts = pending(graph)
        state = graph.get_state(CFG).values

    # Paused again after the task stage; tasks exist only for the approved story
    assert nxt == ("review_story_to_task",)
    assert interrupts[0]["stage"] == "story_to_task"
    assert {t["parent_ids"][0] for t in interrupts[0]["items"]} == {"US-001"}
    assert [s.id for s in state["user_stories"]] == ["US-001"]
    assert [s.id for s in state["rejected_requirements"]["user_stories"]] == ["US-002"]


def test_edited_story_reaches_the_next_stage_with_its_edits():
    llm = ScriptedLLM()
    with hitl_graph(llm) as graph:
        graph.invoke(initial_state(), CFG)
        graph.invoke(Command(resume={"decisions": [
            {"id": "US-001", "action": "edit", "edits": {"title": "Edited by human"}}]}), CFG)
        state = graph.get_state(CFG).values
    assert {s.id: s.title for s in state["user_stories"]}["US-001"] == "Edited by human"


def test_full_review_cycle_ends_completed():
    with hitl_graph(ScriptedLLM()) as graph:
        graph.invoke(initial_state(), CFG)
        for _ in range(3):                             # stories, tasks, acceptance criteria
            nxt, _ = pending(graph)
            if not nxt:
                break
            graph.invoke(Command(resume={"decisions": []}), CFG)
        nxt, _ = pending(graph)
        state = graph.get_state(CFG).values
    assert nxt == ()
    assert len(state["user_stories"]) == 2 and len(state["tasks"]) == 2 and len(state["acceptance_criteria"]) == 2
    assert all(i.review_status == "approved" for i in state["acceptance_criteria"])


def test_rejecting_every_story_ends_the_run_with_nothing_downstream():
    with hitl_graph(ScriptedLLM()) as graph:
        graph.invoke(initial_state(), CFG)
        graph.invoke(Command(resume={"decisions": [
            {"id": "US-001", "action": "reject", "reason": "no"},
            {"id": "US-002", "action": "reject", "reason": "no"}]}), CFG)
        nxt, _ = pending(graph)
        state = graph.get_state(CFG).values
    assert nxt == ()
    assert state["user_stories"] == [] and not state.get("tasks")
    assert len(state["rejected_requirements"]["user_stories"]) == 2


def test_hitl_disabled_never_pauses():
    with hitl_graph(ScriptedLLM()) as graph:
        out = graph.invoke(initial_state(hitl=False), CFG)
        nxt, _ = pending(graph)
    assert nxt == () and "__interrupt__" not in out
    assert len(out["acceptance_criteria"]) == 2
