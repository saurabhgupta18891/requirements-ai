"""Agent: Feature Request → User Stories (stage 1 of the pipeline).

Receives a list of feature requests and generates user stories in
the standard "As a <role>, I want <goal>, so that <benefit>" format.
Each feature request produces 1-N user stories.
"""

import logging
from typing import Any, Dict, List

from tools.models import WorkflowState, Requirement
from tools.llm import get_llm_client, parse_llm_json_response
from config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a senior product manager and requirements engineer for a SaaS company.

Your task is to decompose feature requests into well-structured user stories.

For each feature request, generate 1-5 user stories following these rules:
1. Use the format: "As a <role>, I want <goal>, so that <benefit>"
2. Each story must be independently deliverable (INVEST principles)
3. Include a clear acceptance criteria
4. Set priority using MoSCoW: MUST, SHOULD, COULD, WONT
5. Keep scope small enough to complete in one sprint

Respond ONLY with a valid JSON array. Each item must have:
{
  "id": "US-001",
  "level": "user_story",
  "title": "Short imperative title",
  "description": "As a <role>, I want <goal>, so that <benefit>",
  "rationale": "Why this story matters",
  "priority": "MUST|SHOULD|COULD|WONT",
  "acceptance_criteria": "Given/When/Then or bullet checklist",
  "parent_ids": ["<feature_request_id>"]
}
"""

USER_PROMPT_TEMPLATE = """Product Context:
{product_context}

Feature Requests to decompose:
{feature_requests}

Generate user stories for ALL of the feature requests above.
"""


def _format_requirements(reqs: List[Requirement]) -> str:
    lines = []
    for r in reqs:
        lines.append(f"[{r.id}] {r.title}")
        lines.append(f"  Description: {r.description}")
        if r.rationale:
            lines.append(f"  Rationale: {r.rationale}")
        if r.priority:
            lines.append(f"  Priority: {r.priority}")
        lines.append("")
    return "\n".join(lines)


def _format_product_context(ctx: Any) -> str:
    if ctx is None:
        return "No product context provided."
    parts = [f"Product: {ctx.product_name}"]
    if ctx.overview:
        parts.append(f"Overview: {ctx.overview}")
    if ctx.tech_stack:
        parts.append(f"Tech Stack: {ctx.tech_stack}")
    if ctx.primary_users:
        parts.append(f"Primary Users: {ctx.primary_users}")
    return "\n".join(parts)


def run(state: WorkflowState) -> Dict[str, Any]:
    feature_requests = state.get("feature_requests") or []
    if not feature_requests:
        logger.warning("feature_to_story: no feature requests in state")
        return {"user_stories": [], "current_stage": "story_to_task"}

    model_alias = state.get("model_alias")
    llm = get_llm_client(model_alias)
    product_context = state.get("product_context")

    all_stories: List[Dict[str, Any]] = []
    batch_size = settings.batch_size

    batches = [
        feature_requests[i : i + batch_size]
        for i in range(0, len(feature_requests), batch_size)
    ]

    for batch_idx, batch in enumerate(batches):
        logger.info("feature_to_story: processing batch %d/%d (%d items)", batch_idx + 1, len(batches), len(batch))
        user_message = USER_PROMPT_TEMPLATE.format(
            product_context=_format_product_context(product_context),
            feature_requests=_format_requirements(batch),
        )
        try:
            raw = llm.call(SYSTEM_PROMPT, user_message)
            parsed = parse_llm_json_response(raw)
            all_stories.extend(parsed)
        except Exception as exc:
            logger.error("feature_to_story batch %d failed: %s", batch_idx + 1, exc, exc_info=True)
            # Fail-open: skip the batch, don't abort the pipeline

    # Renumber IDs gap-free
    stories = []
    for idx, item in enumerate(all_stories, start=1):
        item["id"] = f"US-{idx:03d}"
        try:
            stories.append(Requirement(**item))
        except Exception as exc:
            logger.warning("feature_to_story: skipping malformed item %s: %s", item.get("id"), exc)

    logger.info("feature_to_story: generated %d user stories", len(stories))
    return {
        "user_stories": stories,
        "current_stage": "story_to_task",
    }
