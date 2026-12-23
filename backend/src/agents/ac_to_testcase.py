"""Agent: Acceptance Criteria → Test Cases (stage 4 of the pipeline).

Turns each acceptance criterion into 1-2 concrete, executable test cases (functional,
negative or edge). The parent task and story are given to the LLM as context only;
every test case traces back to the acceptance criterion it verifies via `parent_ids`.
"""

import logging
from typing import Any, Dict, List

from config import settings
from tools.llm import get_llm_client, parse_llm_json_response
from tools.models import Requirement, WorkflowState

logger = logging.getLogger(__name__)

MAX_TESTS_PER_AC = 2

SYSTEM_PROMPT = """You are a senior QA engineer designing test cases from acceptance criteria.

For each acceptance criterion, write 1-{max_per_ac} test cases:
1. Every test case verifies exactly ONE acceptance criterion and lists its id in parent_ids
2. Cover the criterion's main behaviour first; add a second test only for a distinct negative or edge scenario
3. test_type is one of: "functional" (expected behaviour), "negative" (invalid input / failure handling), "edge" (boundary or unusual state)
4. preconditions state the system and data state required before the test starts
5. steps are ordered, concrete actions a tester can run, with the actual test data written out (for example an email, a payload field, a count) instead of "valid data" or "some input"
6. EVERY step has an "expected" result that a tester can observe after that step (status code, message, value, UI state). Never write filler such as "response is received", "page loads" or "action succeeds"
7. expected_result is the overall pass condition, observable and measurable (status code, value, message, state change)
8. No implementation detail and no vague words such as "works", "correctly" or "properly" without a measurable meaning

Respond ONLY with a valid JSON array. Each item must have:
{{
  "id": "TC-001",
  "level": "test_case",
  "title": "Short imperative description of what is verified",
  "description": "One sentence: the behaviour under test",
  "test_type": "functional|negative|edge",
  "preconditions": "State required before the test",
  "steps": [{{"action": "...", "expected": "..."}}],
  "expected_result": "Overall pass condition",
  "priority": "MUST|SHOULD|COULD|WONT",
  "parent_ids": ["<acceptance criterion id>"]
}}
"""

USER_PROMPT_TEMPLATE = """Product Context:
{product_context}

Acceptance criteria to design test cases for:
{criteria}

Design test cases for ALL of the acceptance criteria above.
"""


def _format_product_context(ctx: Any) -> str:
    if ctx is None:
        return "No product context provided."
    parts = [f"Product: {ctx.product_name}"]
    if ctx.tech_stack:
        parts.append(f"Tech Stack: {ctx.tech_stack}")
    return "\n".join(parts)


def _format_criteria(
    criteria: List[Requirement], tasks: Dict[str, Requirement], stories: Dict[str, Requirement]
) -> str:
    """Each criterion with the title of its parent task and story as background."""
    lines: List[str] = []
    for ac in criteria:
        lines.append(f"[{ac.id}] {ac.title}")
        lines.append(f"  Criterion: {ac.description}")
        if ac.priority:
            lines.append(f"  Priority: {ac.priority}")
        task = next((tasks[p] for p in ac.parent_ids if p in tasks), None)
        if task:
            lines.append(f"  Task [{task.id}]: {task.title}")
            story = next((stories[p] for p in task.parent_ids if p in stories), None)
            if story:
                lines.append(f"  Story [{story.id}]: {story.title}")
        lines.append("")
    return "\n".join(lines)


def build_test_cases(raw_items: List[Dict[str, Any]], criteria: List[Requirement]) -> List[Requirement]:
    """Validate LLM output: number ids, keep only items tracing to a known criterion."""
    by_id = {ac.id: ac for ac in criteria}
    built: List[Requirement] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        item["level"] = "test_case"
        item["parent_ids"] = [p for p in (item.get("parent_ids") or []) if p in by_id]
        if not item["parent_ids"]:
            logger.warning("ac_to_testcase: dropping test case with no known acceptance criterion: %s", item.get("title"))
            continue
        if not item.get("priority"):
            item["priority"] = by_id[item["parent_ids"][0]].priority
        item["id"] = f"TC-{len(built) + 1:03d}"
        try:
            built.append(Requirement(**item))
        except Exception as exc:
            logger.warning("ac_to_testcase: skipping malformed item %s: %s", item.get("title"), exc)
            item.pop("id", None)
    return built


def run(state: WorkflowState) -> Dict[str, Any]:
    criteria: List[Requirement] = state.get("acceptance_criteria") or []
    if not criteria:
        logger.warning("ac_to_testcase: no acceptance criteria in state")
        return {"test_cases": [], "current_stage": "done"}

    llm = get_llm_client(state.get("model_alias"))
    product_context = _format_product_context(state.get("product_context"))
    tasks = {t.id: t for t in state.get("tasks") or []}
    stories = {s.id: s for s in state.get("user_stories") or []}

    system = SYSTEM_PROMPT.format(max_per_ac=MAX_TESTS_PER_AC)
    batch_size = settings.batch_size
    batches = [criteria[i : i + batch_size] for i in range(0, len(criteria), batch_size)]

    raw_items: List[Dict[str, Any]] = []
    for idx, batch in enumerate(batches, start=1):
        logger.info("ac_to_testcase: processing batch %d/%d (%d items)", idx, len(batches), len(batch))
        message = USER_PROMPT_TEMPLATE.format(
            product_context=product_context,
            criteria=_format_criteria(batch, tasks, stories),
        )
        try:
            raw = llm.call(system, message)
            parsed = parse_llm_json_response(raw)
            # Keep only criteria from this batch, so a stray id cannot attach to another batch.
            batch_ids = {ac.id for ac in batch}
            for item in parsed:
                if isinstance(item, dict):
                    item["parent_ids"] = [p for p in (item.get("parent_ids") or []) if p in batch_ids]
                    raw_items.append(item)
        except Exception as exc:
            logger.error("ac_to_testcase batch %d failed: %s", idx, exc, exc_info=True)

    test_cases = build_test_cases(raw_items, criteria)
    logger.info("ac_to_testcase: generated %d test cases for %d acceptance criteria", len(test_cases), len(criteria))
    return {"test_cases": test_cases, "current_stage": "done"}
