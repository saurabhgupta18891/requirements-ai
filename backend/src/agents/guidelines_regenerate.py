"""Guidelines regeneration: rewrite only the requirements that failed validation."""

import logging
from typing import Any, Dict, List

from agents.guidelines_validation import format_rules, format_test_fields
from tools.llm import get_llm_client, parse_llm_json_response
from tools.models import Requirement, WorkflowState

logger = logging.getLogger(__name__)

# Fields the LLM may change. Identity, level and traceability stay as generated.
_REWRITABLE = (
    "title", "description", "rationale", "priority", "acceptance_criteria",
    # test cases
    "preconditions", "steps", "expected_result",
)

SYSTEM_PROMPT = """You are a requirements editor. Rewrite each requirement so it fully
complies with the writing rules. Keep the original intent and scope; fix only what the
review feedback says is wrong. Do not change ids.

Rules:
{rules}

Respond ONLY with a valid JSON array with one object per requirement:
[{{"id": "<same id>", "title": "...", "description": "...", "rationale": "...", "priority": "MUST|SHOULD|COULD|WONT", "acceptance_criteria": "..."}}]

For test cases (ids starting with TC) return instead:
[{{"id": "<same id>", "title": "...", "description": "...", "preconditions": "...", "steps": [{{"action": "...", "expected": "..."}}], "expected_result": "...", "priority": "MUST|SHOULD|COULD|WONT"}}]
"""


def _format_failing(items: List[Requirement], feedback: Dict[str, Dict[str, Any]]) -> str:
    lines = []
    for r in items:
        lines.append(f"[{r.id}] {r.title}")
        lines.append(f"  Description: {r.description}")
        if r.rationale:
            lines.append(f"  Rationale: {r.rationale}")
        if r.priority:
            lines.append(f"  Priority: {r.priority}")
        if r.acceptance_criteria:
            lines.append(f"  Definition of Done: {r.acceptance_criteria}")
        lines.extend(format_test_fields(r))
        fb = feedback.get(r.id, {})
        lines.append(f"  Review score: {fb.get('score')} — {fb.get('reason', '')}")
        lines.append("")
    return "\n".join(lines)


def merge_rewrites(
    items: List[Requirement], rewrites: List[Dict[str, Any]]
) -> List[Requirement]:
    """Apply rewritten fields to matching items by id; everything else is untouched."""
    by_id = {r["id"]: r for r in rewrites if isinstance(r, dict) and r.get("id")}
    merged: List[Requirement] = []
    for item in items:
        rewrite = by_id.get(item.id)
        if not rewrite:
            merged.append(item)
            continue
        update = {k: rewrite[k] for k in _REWRITABLE if rewrite.get(k)}
        try:
            data = {**item.model_dump(), **update}
            merged.append(Requirement(**data))
        except Exception as exc:
            logger.warning("guidelines_regenerate: bad rewrite for %s, keeping original: %s", item.id, exc)
            merged.append(item)
    return merged


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    """Workflow node: rewrite failing items of `stage`, bump the loop counter."""
    sid = stage["id"]
    key = stage["state_output_key"]
    level = stage.get("guidelines_validation_level")
    items: List[Requirement] = state.get(key) or []
    last = (state.get("guidelines_validation_last_result") or {}).get(sid, {})
    failing_ids = set(last.get("failing_ids", []))
    loops = (state.get("guidelines_validation_loop_count") or {}).get(sid, 0)

    update: Dict[str, Any] = {"guidelines_validation_loop_count": {sid: loops + 1}}
    failing = [r for r in items if r.id in failing_ids]
    if not failing:
        return update

    logger.info("guidelines_regenerate[%s]: rewriting %d/%d items (loop %d)", sid, len(failing), len(items), loops + 1)
    try:
        llm = get_llm_client(state.get("model_alias"))
        raw = llm.call(
            SYSTEM_PROMPT.format(rules=format_rules(level)),
            _format_failing(failing, last.get("scores", {})),
        )
        rewrites = parse_llm_json_response(raw)
    except Exception as exc:
        logger.error("guidelines_regenerate[%s]: failed, keeping originals: %s", sid, exc)
        return update

    rewritten_failing = merge_rewrites(failing, rewrites)
    replacements = {r.id: r for r in rewritten_failing}
    update[key] = [replacements.get(r.id, r) for r in items]
    return update
