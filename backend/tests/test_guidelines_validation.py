"""Guidelines validation scorer and regenerator."""

import json
from unittest.mock import MagicMock, patch

import pytest

from agents import guidelines_regenerate as regen
from agents import guidelines_validation as gv
from tools.models import Requirement

STAGE = {
    "id": "feature_to_story",
    "state_output_key": "user_stories",
    "guidelines_validation_level": "story",
}


def story(id_: str, title: str = "Login", desc: str = "As a user, I want login, so that I can enter") -> Requirement:
    return Requirement(id=id_, level="user_story", title=title, description=desc,
                       priority="MUST", parent_ids=["FR-001"])


def llm_returning(payload) -> MagicMock:
    llm = MagicMock()
    llm.call.return_value = payload if isinstance(payload, str) else json.dumps(payload)
    return llm


def test_rules_file_has_all_three_levels():
    rules = gv.load_rules()
    assert {"story", "task", "acceptance_criteria"} <= set(rules)
    assert all(r["id"] and r["rule"] for level in rules.values() for r in level)


def test_format_rules_lists_ids():
    text = gv.format_rules("story")
    assert "S1:" in text and "As a <role>" in text


def test_score_items_parses_scores_and_reasons():
    llm = llm_returning([{"id": "US-001", "score": 95, "reason": "compliant"},
                         {"id": "US-002", "score": 40, "reason": "S3 missing benefit"}])
    out = gv.score_items(llm, "story", [story("US-001"), story("US-002")])
    assert out["US-001"]["score"] == 95
    assert out["US-002"] == {"score": 40.0, "reason": "S3 missing benefit"}


def test_score_items_clamps_and_ignores_garbage():
    llm = llm_returning([
        {"id": "US-001", "score": 250},
        {"id": "US-002", "score": "abc"},
        {"id": "UNKNOWN", "score": 10},
        "not a dict",
    ])
    out = gv.score_items(llm, "story", [story("US-001"), story("US-002")])
    assert out == {"US-001": {"score": 100.0, "reason": ""}}


def test_score_items_fails_open_on_llm_error():
    llm = MagicMock()
    llm.call.side_effect = RuntimeError("boom")
    assert gv.score_items(llm, "story", [story("US-001")]) == {}


def test_score_items_batches_requests():
    llm = llm_returning([])
    gv.score_items(llm, "story", [story(f"US-{i:03d}") for i in range(25)])
    assert llm.call.call_count == 3  # 10 + 10 + 5


def test_summarize_flags_items_below_threshold():
    res = gv.summarize({"A": {"score": 95, "reason": ""}, "B": {"score": 89.9, "reason": ""}}, 90)
    assert res["failing_ids"] == ["B"]
    assert res["average"] == pytest.approx(92.45)


def test_summarize_threshold_is_inclusive_pass():
    assert gv.summarize({"A": {"score": 90, "reason": ""}}, 90)["failing_ids"] == []


def test_summarize_empty_has_no_average():
    assert gv.summarize({}, 90) == {"threshold": 90, "average": None, "scores": {}, "failing_ids": []}


def test_run_records_result_under_stage_id():
    llm = llm_returning([{"id": "US-001", "score": 50, "reason": "bad"}])
    with patch.object(gv, "get_llm_client", return_value=llm):
        out = gv.run({"user_stories": [story("US-001")], "guidelines_compliance_threshold": 80}, STAGE)
    res = out["guidelines_validation_last_result"]["feature_to_story"]
    assert res["failing_ids"] == ["US-001"]
    assert res["threshold"] == 80


def test_run_uses_default_threshold_from_settings():
    llm = llm_returning([])
    with patch.object(gv, "get_llm_client", return_value=llm):
        out = gv.run({"user_stories": [story("US-001")]}, STAGE)
    assert out["guidelines_validation_last_result"]["feature_to_story"]["threshold"] == gv.settings.guidelines_compliance_threshold


def test_run_with_no_items_does_not_call_llm():
    with patch.object(gv, "get_llm_client") as factory:
        out = gv.run({"user_stories": []}, STAGE)
    factory.assert_not_called()
    assert out["guidelines_validation_last_result"]["feature_to_story"]["failing_ids"] == []


def test_run_fails_open_when_llm_unavailable():
    with patch.object(gv, "get_llm_client", side_effect=RuntimeError("no key")):
        out = gv.run({"user_stories": [story("US-001")]}, STAGE)
    assert out["guidelines_validation_last_result"]["feature_to_story"]["failing_ids"] == []


# ── regenerate ────────────────────────────────────────────────────────────────

def state_with_failures(failing):
    return {
        "user_stories": [story("US-001"), story("US-002")],
        "guidelines_validation_last_result": {
            "feature_to_story": {"failing_ids": failing, "scores": {i: {"score": 30, "reason": "S3"} for i in failing}}
        },
        "guidelines_validation_loop_count": {"feature_to_story": 1},
    }


def test_regenerate_rewrites_only_failing_items():
    llm = llm_returning([{"id": "US-002", "title": "Better title", "description": "As a user, I want X, so that Y"}])
    with patch.object(regen, "get_llm_client", return_value=llm):
        out = regen.run(state_with_failures(["US-002"]), STAGE)

    stories = {s.id: s for s in out["user_stories"]}
    assert stories["US-002"].title == "Better title"
    assert stories["US-002"].parent_ids == ["FR-001"]  # traceability kept
    assert stories["US-002"].level == "user_story"
    assert stories["US-001"].title == "Login"  # untouched
    assert out["guidelines_validation_loop_count"] == {"feature_to_story": 2}
    # only the failing item was sent for rewriting
    assert "[US-002]" in llm.call.call_args.args[1]
    assert "[US-001]" not in llm.call.call_args.args[1]


def test_regenerate_cannot_change_ids_or_parents():
    llm = llm_returning([{"id": "US-002", "title": "T", "parent_ids": ["HACK"], "level": "task"}])
    with patch.object(regen, "get_llm_client", return_value=llm):
        out = regen.run(state_with_failures(["US-002"]), STAGE)
    s = {x.id: x for x in out["user_stories"]}["US-002"]
    assert s.parent_ids == ["FR-001"] and s.level == "user_story"


def test_regenerate_keeps_originals_on_llm_failure_but_counts_loop():
    llm = MagicMock()
    llm.call.side_effect = RuntimeError("down")
    with patch.object(regen, "get_llm_client", return_value=llm):
        out = regen.run(state_with_failures(["US-001"]), STAGE)
    assert "user_stories" not in out
    assert out["guidelines_validation_loop_count"] == {"feature_to_story": 2}


def test_regenerate_noop_when_nothing_failing():
    with patch.object(regen, "get_llm_client") as factory:
        out = regen.run(state_with_failures([]), STAGE)
    factory.assert_not_called()
    assert out == {"guidelines_validation_loop_count": {"feature_to_story": 2}}


def test_merge_rewrites_ignores_malformed_rewrite():
    items = [story("US-001")]
    merged = regen.merge_rewrites(items, [{"id": "US-001", "priority": None}, "junk"])
    assert merged[0].title == "Login"
