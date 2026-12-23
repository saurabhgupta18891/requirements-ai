"""Guidelines validation: score each generated requirement 0-100 against writing rules.

Used as a workflow node after a generation stage. Scoring is fail-open: if the
LLM call or its output is unusable, the affected items are treated as passing so
a scorer outage never blocks the pipeline.
"""

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import settings
from tools.llm import get_llm_client, parse_llm_json_response
from tools.models import Requirement, WorkflowState

logger = logging.getLogger(__name__)

_RULES_PATH = Path(__file__).resolve().parent.parent / "requirements_rules.json"
_SCORE_BATCH = 10

SYSTEM_PROMPT = """You are a strict requirements quality reviewer.

Score each requirement from 0 to 100 against the writing rules below.
100 = fully compliant, 0 = ignores every rule. Be consistent and concise.

Rules:
{rules}

Respond ONLY with a valid JSON array, one object per requirement:
[{{"id": "<requirement id>", "score": <0-100 integer>, "reason": "<one sentence naming the violated rule ids, or 'compliant'>"}}]
"""


@lru_cache(maxsize=1)
def load_rules() -> Dict[str, List[Dict[str, str]]]:
    with open(_RULES_PATH, encoding="utf-8") as f:
        return json.load(f)


def format_rules(level: str) -> str:
    rules = load_rules().get(level, [])
    return "\n".join(f"- {r['id']}: {r['rule']}" for r in rules)


def format_test_fields(r: Requirement) -> List[str]:
    """Prompt lines for the test-case-only fields (empty for other levels)."""
    lines: List[str] = []
    if r.test_type:
        lines.append(f"  Type: {r.test_type}")
    if r.preconditions:
        lines.append(f"  Preconditions: {r.preconditions}")
    for n, step in enumerate(r.steps, start=1):
        lines.append(f"  Step {n}: {step.action} -> {step.expected}")
    if r.expected_result:
        lines.append(f"  Expected result: {r.expected_result}")
    return lines


def _format_items(items: List[Requirement]) -> str:
    lines = []
    for r in items:
        lines.append(f"[{r.id}] {r.title}")
        lines.append(f"  Description: {r.description}")
        if r.acceptance_criteria:
            lines.append(f"  Definition of Done: {r.acceptance_criteria}")
        if r.priority:
            lines.append(f"  Priority: {r.priority}")
        lines.extend(format_test_fields(r))
        lines.append("")
    return "\n".join(lines)


def _clamp_score(value: Any) -> Optional[float]:
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return None


def score_items(llm: Any, level: str, items: List[Requirement]) -> Dict[str, Dict[str, Any]]:
    """Return {requirement_id: {"score": float, "reason": str}} for scorable items.

    Items the LLM did not (or could not) score are omitted — callers treat them as passing.
    """
    system = SYSTEM_PROMPT.format(rules=format_rules(level))
    scores: Dict[str, Dict[str, Any]] = {}
    known_ids = {r.id for r in items}

    for start in range(0, len(items), _SCORE_BATCH):
        batch = items[start : start + _SCORE_BATCH]
        try:
            raw = llm.call(system, _format_items(batch), temperature=0.0)
            parsed = parse_llm_json_response(raw)
        except Exception as exc:
            logger.error("guidelines_validation: scoring batch failed (fail-open): %s", exc)
            continue
        for entry in parsed:
            if not isinstance(entry, dict):
                continue
            rid = entry.get("id")
            score = _clamp_score(entry.get("score"))
            if rid in known_ids and score is not None:
                scores[rid] = {"score": score, "reason": str(entry.get("reason", ""))}
    return scores


def summarize(
    scores: Dict[str, Dict[str, Any]], threshold: float
) -> Dict[str, Any]:
    failing = [rid for rid, s in scores.items() if s["score"] < threshold]
    average = sum(s["score"] for s in scores.values()) / len(scores) if scores else None
    return {
        "threshold": threshold,
        "average": average,
        "scores": scores,
        "failing_ids": failing,
    }


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    """Workflow node: validate the output of `stage` and record the result in state."""
    sid = stage["id"]
    level = stage.get("guidelines_validation_level")
    items: List[Requirement] = state.get(stage["state_output_key"]) or []
    threshold = state.get("guidelines_compliance_threshold")
    if threshold is None:
        threshold = settings.guidelines_compliance_threshold

    if not items or level not in load_rules():
        return {"guidelines_validation_last_result": {sid: summarize({}, threshold)}}

    try:
        llm = get_llm_client(state.get("model_alias"))
        scores = score_items(llm, level, items)
    except Exception as exc:
        logger.error("guidelines_validation[%s]: scorer unavailable (fail-open): %s", sid, exc)
        scores = {}

    result = summarize(scores, threshold)
    logger.info(
        "guidelines_validation[%s]: avg=%s failing=%d/%d (threshold=%.0f)",
        sid, result["average"], len(result["failing_ids"]), len(items), threshold,
    )
    return {"guidelines_validation_last_result": {sid: result}}
