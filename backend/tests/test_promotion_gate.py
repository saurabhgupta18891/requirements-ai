"""Promotion gate structural checks."""

from agents.downstream_promotion import check_structure, run
from tools.models import Requirement


def r(id_, level, parents=(), title="T", desc="D"):
    return Requirement(id=id_, level=level, title=title, description=desc, parent_ids=list(parents))


def rules(violations):
    return {(v["rule"], v["id"]) for v in violations}


def test_complete_hierarchy_passes():
    v = check_structure(
        [r("US-1", "user_story")],
        [r("TASK-1", "task", ["US-1"])],
        [r("AC-1", "acceptance_criteria", ["TASK-1"])],
    )
    assert v == []


def test_task_without_acceptance_criteria_is_flagged():
    v = check_structure(
        [r("US-1", "user_story")],
        [r("TASK-1", "task", ["US-1"]), r("TASK-2", "task", ["US-1"])],
        [r("AC-1", "acceptance_criteria", ["TASK-1"])],
    )
    assert rules(v) == {("task_has_acceptance_criteria", "TASK-2")}


def test_story_without_task_is_flagged():
    v = check_structure(
        [r("US-1", "user_story"), r("US-2", "user_story")],
        [r("TASK-1", "task", ["US-1"])],
        [],
    )
    assert rules(v) == {("story_has_task", "US-2")}


def test_orphans_and_dangling_parents_are_flagged():
    v = check_structure(
        [r("US-1", "user_story")],
        [r("TASK-1", "task", []), r("TASK-2", "task", ["US-99"])],
        [r("AC-1", "acceptance_criteria", []), r("AC-2", "acceptance_criteria", ["TASK-99"])],
    )
    found = rules(v)
    assert ("task_has_parent", "TASK-1") in found
    assert ("task_parent_exists", "TASK-2") in found
    assert ("ac_has_parent", "AC-1") in found
    assert ("ac_parent_exists", "AC-2") in found


def test_empty_text_is_flagged():
    v = check_structure([r("US-1", "user_story", title=" ")], [], [])
    assert rules(v) == {("non_empty_text", "US-1")}


def test_missing_lower_levels_are_not_violations():
    # Stories only (e.g. pipeline stopped early): nothing to link yet.
    assert check_structure([r("US-1", "user_story")], [], []) == []


def test_run_reports_without_changing_stage():
    out = run(
        {"user_stories": [r("US-1", "user_story")], "tasks": [r("TASK-1", "task", ["US-1"])],
         "acceptance_criteria": [r("AC-1", "acceptance_criteria", ["TASK-9"])]},
        {"id": "task_to_acceptance"},
    )
    gate = out["plugin_data"]["promotion_gate"]
    assert gate["passed"] is False
    assert {v["rule"] for v in gate["violations"]} == {"task_has_acceptance_criteria", "ac_parent_exists"}
    assert "current_stage" not in out


def test_run_passes_on_clean_state():
    out = run({}, {"id": "task_to_acceptance"})
    assert out["plugin_data"]["promotion_gate"] == {"passed": True, "violations": []}
