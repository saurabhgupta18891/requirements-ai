"""Workflow node: drop generated requirements that duplicate existing ones.

Duplicates are removed from the stage output and recorded, with the matched
existing requirement, under the stage's `existing_key` (e.g. `user_stories_existing`).
"""

import logging
from typing import Any, Dict, List

from tools.llm import get_llm_client
from tools.models import Requirement, WorkflowState
from tools.requirement_dedup import dedup_items

logger = logging.getLogger(__name__)


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    key = stage["state_output_key"]
    existing_key = stage.get("existing_key")
    items: List[Requirement] = state.get(key) or []
    if not items or not existing_key:
        return {}

    level = items[0].level
    try:
        llm = get_llm_client(state.get("model_alias"))
    except Exception as exc:
        logger.warning("delta_requirement[%s]: no LLM for verification, embedding-only: %s", stage["id"], exc)
        llm = None

    new_items, matches = dedup_items(items, level, threshold=state.get("dedup_threshold"), llm=llm)
    if not matches:
        return {existing_key: []}
    return {key: new_items, existing_key: matches}
