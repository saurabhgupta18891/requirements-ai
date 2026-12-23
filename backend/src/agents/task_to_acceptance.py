"""Agent: Task → Acceptance Criteria (stage 3 of the pipeline).

Receives a list of engineering tasks and generates detailed, testable
acceptance criteria for each one in Given/When/Then format.
"""

import logging
from typing import Any, Dict, List

from tools.models import WorkflowState, Requirement
from tools.llm import get_llm_client, parse_llm_json_response
from config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a QA lead writing testable acceptance criteria for engineering tasks.

For each task, generate 2-5 acceptance criteria items:
1. Use Given/When/Then format for each criterion
2. Each criterion must be independently verifiable by an automated or manual test
3. Cover the happy path, at least one edge case, and one error/failure scenario
4. Reference the parent task ID in parent_ids
5. Keep each criterion atomic — one behaviour per item

Respond ONLY with a valid JSON array. Each item must have:
{
  "id": "AC-001",
  "level": "acceptance_criteria",
  "title": "Short description of the criterion",
  "description": "Given <precondition>, When <action>, Then <expected outcome>",
  "rationale": "What risk or requirement this criterion covers",
  "priority": "MUST|SHOULD|COULD|WONT",
  "parent_ids": ["<task_id>"]
}
"""

USER_PROMPT_TEMPLATE = """Product Context:
{product_context}

Tasks to generate acceptance criteria for:
{tasks}

Generate acceptance criteria for ALL of the tasks above.
"""


def _format_requirements(reqs: List[Requirement]) -> str:
    lines = []
    for r in reqs:
        lines.append(f"[{r.id}] {r.title}")
        lines.append(f"  Description: {r.description}")
        if r.acceptance_criteria:
            lines.append(f"  Definition of Done: {r.acceptance_criteria}")
        if r.service:
            lines.append(f"  Service: {r.service}")
        lines.append("")
    return "\n".join(lines)


def _format_product_context(ctx: Any) -> str:
    if ctx is None:
        return "No product context provided."
    parts = [f"Product: {ctx.product_name}"]
    if ctx.tech_stack:
        parts.append(f"Tech Stack: {ctx.tech_stack}")
    return "\n".join(parts)


def run(state: WorkflowState) -> Dict[str, Any]:
    tasks = state.get("tasks") or []
    if not tasks:
        logger.warning("task_to_acceptance: no tasks in state")
        return {"acceptance_criteria": [], "current_stage": "done"}

    model_alias = state.get("model_alias")
    llm = get_llm_client(model_alias)
    product_context = state.get("product_context")

    all_ac: List[Dict[str, Any]] = []
    batch_size = settings.batch_size

    batches = [tasks[i : i + batch_size] for i in range(0, len(tasks), batch_size)]

    for batch_idx, batch in enumerate(batches):
        logger.info(
            "task_to_acceptance: processing batch %d/%d (%d items)",
            batch_idx + 1, len(batches), len(batch),
        )
        user_message = USER_PROMPT_TEMPLATE.format(
            product_context=_format_product_context(product_context),
            tasks=_format_requirements(batch),
        )
        try:
            raw = llm.call(SYSTEM_PROMPT, user_message)
            parsed = parse_llm_json_response(raw)
            all_ac.extend(parsed)
        except Exception as exc:
            logger.error("task_to_acceptance batch %d failed: %s", batch_idx + 1, exc, exc_info=True)

    ac_items = []
    for idx, item in enumerate(all_ac, start=1):
        item["id"] = f"AC-{idx:03d}"
        try:
            ac_items.append(Requirement(**item))
        except Exception as exc:
            logger.warning("task_to_acceptance: skipping malformed item %s: %s", item.get("id"), exc)

    logger.info("task_to_acceptance: generated %d acceptance criteria", len(ac_items))
    return {
        "acceptance_criteria": ac_items,
        "current_stage": "ac_to_testcase" if state.get("tc_enabled") else "done",
    }
