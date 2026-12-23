"""Promotion gate: structural checks before results are handed downstream.

Report-only — it never blocks the run. The outcome is stored in
`plugin_data["promotion_gate"]` as {"passed": bool, "violations": [...]}.
"""

import logging
from typing import Any, Dict, List, Optional

from tools.models import Requirement, WorkflowState

logger = logging.getLogger(__name__)


def _violation(rule: str, item_id: str, message: str) -> Dict[str, str]:
    return {"rule": rule, "id": item_id, "message": message}


def check_structure(
    stories: List[Requirement],
    tasks: List[Requirement],
    acceptance: List[Requirement],
    test_cases: Optional[List[Requirement]] = None,
) -> List[Dict[str, str]]:
    violations: List[Dict[str, str]] = []
    story_ids = {s.id for s in stories}
    task_ids = {t.id for t in tasks}

    # Only enforce each link once the lower level exists at all.
    if tasks:
        parents_with_tasks = {p for t in tasks for p in t.parent_ids}
        for s in stories:
            if s.id not in parents_with_tasks:
                violations.append(_violation("story_has_task", s.id, "User story has no task"))
        for t in tasks:
            if not t.parent_ids:
                violations.append(_violation("task_has_parent", t.id, "Task has no parent story"))
            elif story_ids and not set(t.parent_ids) & story_ids:
                violations.append(_violation("task_parent_exists", t.id, f"Parent {t.parent_ids} not among user stories"))

    if acceptance:
        parents_with_ac = {p for a in acceptance for p in a.parent_ids}
        for t in tasks:
            if t.id not in parents_with_ac:
                violations.append(_violation("task_has_acceptance_criteria", t.id, "Task has no acceptance criteria"))
        for a in acceptance:
            if not a.parent_ids:
                violations.append(_violation("ac_has_parent", a.id, "Acceptance criterion has no parent task"))
            elif task_ids and not set(a.parent_ids) & task_ids:
                violations.append(_violation("ac_parent_exists", a.id, f"Parent {a.parent_ids} not among tasks"))

    if test_cases:
        ac_ids = {a.id for a in acceptance}
        parents_with_tests = {p for tc in test_cases for p in tc.parent_ids}
        for a in acceptance:
            if a.id not in parents_with_tests:
                violations.append(_violation("ac_has_test_case", a.id, "Acceptance criterion has no test case"))
        for tc in test_cases:
            if not tc.parent_ids:
                violations.append(_violation("tc_has_parent", tc.id, "Test case has no parent acceptance criterion"))
            elif ac_ids and not set(tc.parent_ids) & ac_ids:
                violations.append(_violation("tc_parent_exists", tc.id, f"Parent {tc.parent_ids} not among acceptance criteria"))
            if not tc.steps:
                violations.append(_violation("tc_has_steps", tc.id, "Test case has no steps"))
            for n, step in enumerate(tc.steps, start=1):
                if not step.expected.strip():
                    violations.append(_violation("tc_steps_have_expected", tc.id, f"Step {n} has no expected result"))
            if not (tc.expected_result or "").strip():
                violations.append(_violation("tc_has_expected_result", tc.id, "Test case has no expected result"))

    for item in [*stories, *tasks, *acceptance, *(test_cases or [])]:
        if not item.title.strip() or not item.description.strip():
            violations.append(_violation("non_empty_text", item.id, "Title or description is empty"))
    return violations


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    violations = check_structure(
        state.get("user_stories") or [],
        state.get("tasks") or [],
        state.get("acceptance_criteria") or [],
        state.get("test_cases") or [],
    )
    passed = not violations
    logger.info("promotion_gate[%s]: passed=%s violations=%d", stage["id"], passed, len(violations))
    return {"plugin_data": {"promotion_gate": {"passed": passed, "violations": violations}}}
