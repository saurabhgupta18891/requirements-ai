"""Requirement / ProductContext model behaviour."""

import pytest
from pydantic import ValidationError

from tools.models import ProductContext, Requirement, normalize_priority


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("critical", "MUST"),
        ("High", "MUST"),
        ("p0", "MUST"),
        ("medium", "SHOULD"),
        ("P2", "SHOULD"),
        ("low", "COULD"),
        ("won't", "WONT"),
        ("must", "MUST"),
        ("  should  ", "SHOULD"),
    ],
)
def test_priority_aliases_normalize(raw, expected):
    assert normalize_priority(raw) == expected


def test_priority_none_stays_none():
    assert normalize_priority(None) is None
    r = Requirement(id="X-1", level="task", title="t", description="d")
    assert r.priority is None


def test_priority_unknown_is_uppercased_not_dropped():
    assert normalize_priority("urgent") == "URGENT"


def test_list_fields_are_joined_with_newlines():
    r = Requirement(
        id="X-1",
        level="task",
        title="t",
        description=["a", "b"],
        rationale=["why1", "why2"],
        acceptance_criteria=["c1", "c2"],
    )
    assert r.description == "a\nb"
    assert r.rationale == "why1\nwhy2"
    assert r.acceptance_criteria == "c1\nc2"


def test_defaults():
    r = Requirement(id="X-1", level="user_story", title="t", description="d")
    assert r.parent_ids == []
    assert r.source_ids == []
    assert r.is_existing is False
    assert r.is_moved is False
    assert r.service is None


def test_default_lists_are_not_shared_between_instances():
    a = Requirement(id="A", level="task", title="t", description="d")
    b = Requirement(id="B", level="task", title="t", description="d")
    a.parent_ids.append("US-1")
    assert b.parent_ids == []


def test_invalid_level_rejected():
    with pytest.raises(ValidationError):
        Requirement(id="X-1", level="epic", title="t", description="d")


def test_missing_required_field_rejected():
    with pytest.raises(ValidationError):
        Requirement(id="X-1", level="task", title="t")


def test_product_context_requires_product_name():
    with pytest.raises(ValidationError):
        ProductContext()
    ctx = ProductContext(product_name="Acme")
    assert ctx.product_name == "Acme"
    assert ctx.tech_stack is None
