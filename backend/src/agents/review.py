"""Human-in-the-loop review node.

After a generation stage the graph pauses here with `interrupt()`. The API returns the
pending items to the UI; the reviewer's decisions arrive through `Command(resume=...)`:

    {"decisions": [{"id": "US-001", "action": "approve"},
                   {"id": "US-002", "action": "reject", "reason": "Too broad"},
                   {"id": "US-003", "action": "edit", "edits": {"title": "..."}}],
     "model_alias": "gpt-4.1"}            # optional: switch model for later stages

Approved and edited items flow on to the next stage. Rejected items are held back in
`rejected_requirements[<stage output key>]`. Items with no decision default to approved.
"""

import logging
from typing import Any, Dict, List, Literal, Optional, Tuple

from langgraph.types import interrupt
from pydantic import BaseModel, ValidationError

from tools.models import Requirement, WorkflowState
from tools.review_store import write_review_records

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = (
    "title", "description", "rationale", "priority", "acceptance_criteria", "service", "module",
    # test cases
    "test_type", "preconditions", "steps", "expected_result",
)


class ReviewError(ValueError):
    """The submitted decisions are invalid for the pending items."""


class ReviewDecision(BaseModel):
    id: str
    action: Literal["approve", "reject", "edit"]
    reason: Optional[str] = None
    edits: Optional[Dict[str, Any]] = None


def parse_decisions(raw: List[Dict[str, Any]]) -> List[ReviewDecision]:
    decisions = []
    for entry in raw or []:
        try:
            decisions.append(ReviewDecision(**entry))
        except (ValidationError, TypeError) as exc:
            raise ReviewError(f"Invalid decision {entry!r}: {exc}") from exc
    return decisions


def validate_decisions(item_ids: List[str], decisions: List[ReviewDecision]) -> None:
    """Raise ReviewError unless every decision is well-formed and targets a pending item once."""
    known = set(item_ids)
    seen: set = set()
    for d in decisions:
        if d.id not in known:
            raise ReviewError(f"Decision for unknown item '{d.id}'")
        if d.id in seen:
            raise ReviewError(f"More than one decision for '{d.id}'")
        seen.add(d.id)
        if d.action == "reject" and not (d.reason or "").strip():
            raise ReviewError(f"A reason is required to reject '{d.id}'")
        if d.action == "edit":
            if not d.edits:
                raise ReviewError(f"No edits given for '{d.id}'")
            bad = sorted(set(d.edits) - set(EDITABLE_FIELDS))
            if bad:
                raise ReviewError(f"Fields not editable for '{d.id}': {', '.join(bad)}")


def apply_decisions(
    items: List[Requirement], decisions: List[ReviewDecision]
) -> Tuple[List[Requirement], List[Requirement], List[Dict[str, Any]]]:
    """Return (kept, rejected, audit_records). Undecided items are kept as approved."""
    validate_decisions([i.id for i in items], decisions)
    by_id = {d.id: d for d in decisions}
    kept: List[Requirement] = []
    rejected: List[Requirement] = []
    records: List[Dict[str, Any]] = []

    for item in items:
        d = by_id.get(item.id)
        if d is None or d.action == "approve":
            kept.append(item.model_copy(update={"review_status": "approved", "review_comment": d.reason if d else None}))
            if d is not None:
                records.append({"requirement_id": item.id, "decision": "approved", "comment": d.reason})
        elif d.action == "reject":
            rejected.append(item.model_copy(update={"review_status": "rejected", "review_comment": d.reason}))
            records.append({"requirement_id": item.id, "decision": "rejected", "comment": d.reason})
        else:  # edit
            before = item.model_dump()  # plain data: nested steps must stay JSON-serialisable
            diff = {f: [before.get(f), v] for f, v in d.edits.items() if before.get(f) != v}
            try:
                edited = Requirement(**{**item.model_dump(), **d.edits, "review_status": "approved", "review_comment": d.reason})
            except ValidationError as exc:
                raise ReviewError(f"Invalid edits for '{item.id}': {exc}") from exc
            kept.append(edited)
            records.append({"requirement_id": item.id, "decision": "edited", "comment": d.reason, "edited_fields": diff})
    return kept, rejected, records


def run(state: WorkflowState, stage: Dict[str, Any]) -> Dict[str, Any]:
    """Workflow node: pause for review of `stage`'s output, then apply the decisions."""
    sid = stage["id"]
    key = stage["state_output_key"]
    items: List[Requirement] = state.get(key) or []
    if not items:
        return {}

    resume = interrupt({
        "stage": sid,
        "state_key": key,
        "items": [i.model_dump() for i in items],
    })

    decisions = parse_decisions((resume or {}).get("decisions", []))
    kept, rejected, records = apply_decisions(items, decisions)

    thread_id = state.get("thread_id")
    if thread_id and records:
        try:
            write_review_records(thread_id, sid, records)
        except Exception:
            # The audit log must not lose the reviewer's work: log and continue.
            logger.exception("review[%s]: failed to write review_records for %s", sid, thread_id)

    rejected_all = dict(state.get("rejected_requirements") or {})
    if rejected:
        rejected_all[key] = rejected
    else:
        rejected_all.pop(key, None)

    update: Dict[str, Any] = {
        key: kept,
        "rejected_requirements": rejected_all,
        "last_review_comment": next((r.review_comment for r in rejected if r.review_comment), None),
    }
    if (resume or {}).get("model_alias"):
        update["model_alias"] = resume["model_alias"]

    logger.info("review[%s]: %d kept (%d edited), %d rejected", sid, len(kept),
                sum(1 for r in records if r["decision"] == "edited"), len(rejected))
    return update
