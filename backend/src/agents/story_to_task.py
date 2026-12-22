"""Agent: User Story → Tasks (stage 2 of the pipeline).

Receives approved user stories and breaks each into concrete
engineering tasks — small enough for a developer to pick up and
complete independently (1-2 days of work).
"""

import logging
from typing import Any, Dict, List

from tools.models import WorkflowState, Requirement
from tools.llm import get_llm_client, parse_llm_json_response
from config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a senior software engineer decomposing user stories into engineering tasks.

For each user story, generate 1-5 concrete implementation tasks:
1. Each task must be independently completable by one developer in 1-2 days
2. Tasks must be specific: name the files, services, APIs or components involved
3. Include a clear definition of done
4. Set priority matching the parent story unless a dependency changes it
5. Reference the parent story ID in parent_ids

Respond ONLY with a valid JSON array. Each item must have:
{
  "id": "TASK-001",
  "level": "task",
  "title": "Short imperative verb phrase",
  "description": "Specific technical description of what to implement",
  "rationale": "Why this task is needed for the story",
  "priority": "MUST|SHOULD|COULD|WONT",
  "acceptance_criteria": "Definition of Done — measurable completion criteria",
  "parent_ids": ["<user_story_id>"],
  "service": "name of the service or repo this task belongs to",
  "module": "name of the module or component"
}
"""

USER_PROMPT_TEMPLATE = """Product Context:
{product_context}

User Stories to decompose into tasks:
{user_stories}

Generate implementation tasks for ALL of the user stories above.
"""


def _format_requirements(reqs: List[Requirement]) -> str:
    lines = []
    for r in reqs:
        lines.append(f"[{r.id}] {r.title}")
        lines.append(f"  Description: {r.description}")
        if r.acceptance_criteria:
            lines.append(f"  Acceptance Criteria: {r.acceptance_criteria}")
        if r.priority:
            lines.append(f"  Priority: {r.priority}")
        lines.append("")
    return "\n".join(lines)


def _format_product_context(ctx: Any) -> str:
    if ctx is None:
        return "No product context provided."
    parts = [f"Product: {ctx.product_name}"]
    if ctx.tech_stack:
        parts.append(f"Tech Stack: {ctx.tech_stack}")
    if ctx.repositories:
        parts.append(f"Repositories: {ctx.repositories}")
    return "\n".join(parts)


def run(state: WorkflowState) -> Dict[str, Any]:
    user_stories = state.get("user_stories") or []
    if not user_stories:
        logger.warning("story_to_task: no user stories in state")
        return {"tasks": [], "current_stage": "done"}

    model_alias = state.get("model_alias")
    llm = get_llm_client(model_alias)
    product_context = state.get("product_context")

    all_tasks: List[Dict[str, Any]] = []
    batch_size = settings.batch_size

    batches = [
        user_stories[i : i + batch_size]
        for i in range(0, len(user_stories), batch_size)
    ]

    for batch_idx, batch in enumerate(batches):
        logger.info("story_to_task: processing batch %d/%d (%d items)", batch_idx + 1, len(batches), len(batch))
        user_message = USER_PROMPT_TEMPLATE.format(
            product_context=_format_product_context(product_context),
            user_stories=_format_requirements(batch),
        )
        try:
            raw = llm.call(SYSTEM_PROMPT, user_message)
            parsed = parse_llm_json_response(raw)
            all_tasks.extend(parsed)
        except Exception as exc:
            logger.error("story_to_task batch %d failed: %s", batch_idx + 1, exc, exc_info=True)

    tasks = []
    for idx, item in enumerate(all_tasks, start=1):
        item["id"] = f"TASK-{idx:03d}"
        try:
            tasks.append(Requirement(**item))
        except Exception as exc:
            logger.warning("story_to_task: skipping malformed item %s: %s", item.get("id"), exc)

    logger.info("story_to_task: generated %d tasks", len(tasks))
    return {
        "tasks": tasks,
        "current_stage": "task_to_acceptance",
    }
