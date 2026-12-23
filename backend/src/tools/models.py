import operator
from typing import Any, Dict, List, Literal, Optional, TypedDict, Annotated
from pydantic import BaseModel, Field, field_validator


RequirementLevel = Literal[
    "feature_request",
    "user_story",
    "task",
    "acceptance_criteria",
    "test_case",
]

RequirementPriority = Literal["MUST", "SHOULD", "COULD", "WONT"]

PRIORITY_MAP = {
    "critical": "MUST", "high": "MUST", "must": "MUST", "p0": "MUST", "p1": "MUST",
    "medium": "SHOULD", "should": "SHOULD", "p2": "SHOULD",
    "low": "COULD", "could": "COULD", "p3": "COULD",
    "wont": "WONT", "won't": "WONT",
}


def normalize_priority(value: Any) -> Any:
    if value is None:
        return value
    return PRIORITY_MAP.get(str(value).strip().lower(), str(value).strip().upper())


def last_value_reducer(existing, new):
    return new


TestType = Literal["functional", "negative", "edge"]


class TestStep(BaseModel):
    __test__ = False  # not a pytest test class

    action: str
    expected: str = ""


class Requirement(BaseModel):
    id: str
    level: RequirementLevel
    title: str
    description: str
    rationale: Optional[str] = None
    priority: Optional[str] = None
    acceptance_criteria: Optional[str] = None

    # Test cases only (level == "test_case"); None / empty for every other level
    test_type: Optional[TestType] = None
    preconditions: Optional[str] = None
    steps: List[TestStep] = []
    expected_result: Optional[str] = None

    # Traceability
    parent_ids: List[str] = []
    source_ids: List[str] = []

    # Allocation (maps to SaaS domain: service → module)
    service: Optional[str] = None
    module: Optional[str] = None

    # Provenance
    is_existing: bool = False
    is_moved: bool = False

    # Human review (HITL): set by the review node; None until a reviewer has decided
    review_status: Optional[Literal["approved", "rejected"]] = None
    review_comment: Optional[str] = None

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, v: Any) -> Any:
        return normalize_priority(v)

    @field_validator("steps", mode="before")
    @classmethod
    def _coerce_steps(cls, v: Any) -> Any:
        """Accept plain strings as steps (LLMs often return them) and drop empty entries."""
        if v is None:
            return []
        if isinstance(v, str):
            v = [line for line in v.splitlines() if line.strip()]
        steps = []
        for item in v:
            if isinstance(item, str):
                if item.strip():
                    steps.append({"action": item.strip(), "expected": ""})
            else:
                steps.append(item)
        return steps

    @field_validator("test_type", mode="before")
    @classmethod
    def _normalize_test_type(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().lower()
            return {"positive": "functional", "happy": "functional", "happy_path": "functional",
                    "error": "negative", "edge_case": "edge", "boundary": "edge"}.get(v, v) or None
        return v

    @field_validator("title", "description", "rationale", "acceptance_criteria", "preconditions", "expected_result", mode="before")
    @classmethod
    def _coerce_list_to_str(cls, v: Any) -> Any:
        if isinstance(v, list):
            return "\n".join(str(i) for i in v)
        return v


class ProductContext(BaseModel):
    product_name: str
    domain: Optional[str] = None
    overview: Optional[str] = None
    primary_users: Optional[str] = None
    tech_stack: Optional[str] = None
    repositories: Optional[str] = None
    in_scope: Optional[str] = None
    out_of_scope: Optional[str] = None
    non_functional_reqs: Optional[str] = None
    glossary: Optional[str] = None


class ExistingMatch(BaseModel):
    level: RequirementLevel
    generated_id: str
    generated_title: str
    generated_description: str
    existing_id: str
    existing_title: Optional[str] = None
    similarity: float


class RequirementsState(TypedDict, total=False):
    feature_requests: Annotated[List[Requirement], last_value_reducer]
    user_stories: Annotated[List[Requirement], last_value_reducer]
    tasks: Annotated[List[Requirement], last_value_reducer]
    acceptance_criteria: Annotated[List[Requirement], last_value_reducer]
    test_cases: Annotated[List[Requirement], last_value_reducer]

    # Dedup: items that already exist
    user_stories_existing: Annotated[List[ExistingMatch], last_value_reducer]
    tasks_existing: Annotated[List[ExistingMatch], last_value_reducer]
    acceptance_criteria_existing: Annotated[List[ExistingMatch], last_value_reducer]
    test_cases_existing: Annotated[List[ExistingMatch], last_value_reducer]

    current_stage: Annotated[str, last_value_reducer]


class WorkflowState(RequirementsState, total=False):
    # Context
    product_context: Annotated[ProductContext, last_value_reducer]
    thread_id: Annotated[Optional[str], last_value_reducer]

    # Controls
    hitl_enabled: Annotated[bool, last_value_reducer]
    tc_enabled: Annotated[bool, last_value_reducer]
    ia_enabled: Annotated[bool, last_value_reducer]
    # Quality steps run only when explicitly True (LangGraph defaults unset bools to False).
    guidelines_enabled: Annotated[bool, last_value_reducer]
    dedup_enabled: Annotated[bool, last_value_reducer]

    # Per-run settings
    model_alias: Annotated[Optional[str], last_value_reducer]
    dedup_threshold: Annotated[Optional[float], last_value_reducer]
    guidelines_compliance_threshold: Annotated[Optional[float], last_value_reducer]
    max_regeneration_loops: Annotated[Optional[int], last_value_reducer]

    # Review
    last_review_comment: Annotated[Optional[str], last_value_reducer]
    rejected_requirements: Annotated[Optional[Dict[str, List[Any]]], last_value_reducer]

    # Guidelines validation
    guidelines_validation_loop_count: Annotated[Dict[str, int], operator.or_]
    guidelines_validation_last_result: Annotated[Dict[str, Any], operator.or_]

    # Impact Analysis
    impact_edited_ids: Annotated[Optional[List[str]], last_value_reducer]

    # Extension bag for custom agents
    plugin_data: Annotated[Dict[str, Any], operator.or_]
