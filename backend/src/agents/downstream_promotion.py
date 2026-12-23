"""Promotion gate: structural checks before results are handed downstream.

Report-only — it never blocks the run. The outcome is stored in
`plugin_data["promotion_gate"]` as {"passed": bool, "violations": [...]}.
"""

import logging
from typing import Any, Dict, List

from tools.models import Requirement, WorkflowState

logger = logging.getLogger(__name__)


def _violation(rule: str, item_id: str, message: str) -> Dict[str, str]:
    return {"rule": rule, "id": item_id, "message": message}


def check_structure(
    stories: List[Requirement],
    tasks: List[Requirement],
    acceptance: List[Requirement],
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

    for item in [*stories, *tasks, *acceptance]:
        if not item.title.strip() or not item.description.strip():
            violations.append(_violation("non_empty_text", item.id, "Title or description is empty"))
    return violations


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    violations = check_structure(
        state.get("user_stories") or [],
        state.get("tasks") or [],
        state.get("acceptance_criteria") or [],
    )
    passed = not violations
    logger.info("promotion_gate[%s]: passed=%s violations=%d", stage["id"], passed, len(violations))
    return {"plugin_data": {"promotion_gate": {"passed": passed, "violations": violations}}}
