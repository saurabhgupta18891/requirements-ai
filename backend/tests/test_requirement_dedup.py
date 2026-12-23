"""Two-step dedup: embedding match → LLM verify, with graceful degradation."""

import json
from unittest.mock import MagicMock, patch

import pytest

from agents import delta_requirement
from tools import embeddings, requirement_dedup as rd
from tools.models import Requirement


def story(id_: str, title: str = "Login") -> Requirement:
    return Requirement(id=id_, level="user_story", title=title, description=f"{title} desc")


def cand(rid="EX-1", sim=0.95) -> rd.Candidate:
    return rd.Candidate(requirement_id=rid, title="Password login", description="d", similarity=sim)


def verdict_llm(is_dup: bool) -> MagicMock:
    llm = MagicMock()
    llm.call.return_value = json.dumps({"is_duplicate": is_dup, "confidence": 0.9, "reason": "r"})
    return llm


@pytest.fixture
def patched():
    with patch.object(rd, "embed_texts") as emb, patch.object(rd, "find_candidates") as find:
        emb.side_effect = lambda texts: [[0.1, 0.2] for _ in texts]
        yield emb, find


def test_no_candidate_above_threshold_keeps_item(patched):
    _, find = patched
    find.return_value = [cand(sim=0.5)]
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=verdict_llm(True))
    assert [i.id for i in new] == ["US-1"] and matches == []


def test_embedding_match_confirmed_by_llm_is_flagged(patched):
    _, find = patched
    find.return_value = [cand("EX-1", 0.93)]
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=verdict_llm(True))
    assert new == []
    assert matches[0].generated_id == "US-1"
    assert matches[0].existing_id == "EX-1"
    assert matches[0].existing_title == "Password login"
    assert matches[0].similarity == pytest.approx(0.93)
    assert matches[0].level == "user_story"


def test_llm_rejects_embedding_match_keeps_item(patched):
    _, find = patched
    find.return_value = [cand(sim=0.9)]
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=verdict_llm(False))
    assert [i.id for i in new] == ["US-1"] and matches == []


def test_llm_failure_falls_back_to_embedding_only(patched):
    _, find = patched
    find.return_value = [cand(sim=0.9)]
    llm = MagicMock()
    llm.call.side_effect = RuntimeError("down")
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=llm)
    assert new == [] and len(matches) == 1


def test_unparseable_llm_verdict_falls_back_to_embedding_only(patched):
    _, find = patched
    find.return_value = [cand(sim=0.9)]
    llm = MagicMock()
    llm.call.return_value = "I think so"
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=llm)
    assert len(matches) == 1


def test_no_llm_uses_embedding_only(patched):
    _, find = patched
    find.return_value = [cand(sim=0.9)]
    new, matches = rd.dedup_items([story("US-1")], "user_story", threshold=0.85, llm=None)
    assert len(matches) == 1


def test_embedding_failure_keeps_everything_as_new():
    with patch.object(rd, "embed_texts", side_effect=RuntimeError("api down")):
        new, matches = rd.dedup_items([story("US-1"), story("US-2")], "user_story", llm=verdict_llm(True))
    assert [i.id for i in new] == ["US-1", "US-2"] and matches == []


def test_search_failure_keeps_only_that_item_as_new(patched):
    _, find = patched
    find.side_effect = [RuntimeError("no table"), [cand(sim=0.95)]]
    new, matches = rd.dedup_items([story("US-1"), story("US-2")], "user_story", threshold=0.85, llm=None)
    assert [i.id for i in new] == ["US-1"]
    assert [m.generated_id for m in matches] == ["US-2"]


def test_mixed_batch(patched):
    _, find = patched
    find.side_effect = [[cand(sim=0.95)], [cand(sim=0.2)], [cand(sim=0.9)]]
    new, matches = rd.dedup_items(
        [story("US-1"), story("US-2"), story("US-3")], "user_story", threshold=0.85, llm=None
    )
    assert [i.id for i in new] == ["US-2"]
    assert [m.generated_id for m in matches] == ["US-1", "US-3"]


def test_empty_input_makes_no_calls(patched):
    emb, _ = patched
    assert rd.dedup_items([], "user_story") == ([], [])
    emb.assert_not_called()


def test_default_threshold_comes_from_settings(patched):
    _, find = patched
    find.return_value = [cand(sim=rd.settings.dedup_similarity_threshold - 0.01)]
    new, _ = rd.dedup_items([story("US-1")], "user_story", llm=None)
    assert len(new) == 1


# ── pgvector SQL ──────────────────────────────────────────────────────────────

def test_find_candidates_queries_same_level_ordered_by_cosine_distance():
    cur = MagicMock()
    cur.fetchall.return_value = [("EX-1", "t", "d", 0.91)]
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cur
    with patch.object(rd, "_conn", return_value=conn):
        out = rd.find_candidates([0.5, 0.25], "task", 3)

    sql, params = cur.execute.call_args.args
    assert "<=>" in sql and "WHERE level = %s" in sql
    assert params == ("[0.50000000,0.25000000]", "task", "[0.50000000,0.25000000]", 3)
    assert out == [rd.Candidate(requirement_id="EX-1", title="t", description="d", similarity=0.91)]


# ── workflow node ─────────────────────────────────────────────────────────────

STAGE = {"id": "feature_to_story", "state_output_key": "user_stories", "existing_key": "user_stories_existing"}


def test_node_removes_duplicates_and_records_matches():
    dup = [rd.ExistingMatch(level="user_story", generated_id="US-1", generated_title="Login",
                            generated_description="d", existing_id="EX-1", similarity=0.9)]
    with patch.object(delta_requirement, "get_llm_client"), \
         patch.object(delta_requirement, "dedup_items", return_value=([story("US-2")], dup)):
        out = delta_requirement.run({"user_stories": [story("US-1"), story("US-2")]}, STAGE)
    assert [s.id for s in out["user_stories"]] == ["US-2"]
    assert out["user_stories_existing"] == dup


def test_node_leaves_items_untouched_when_no_duplicates():
    with patch.object(delta_requirement, "get_llm_client"), \
         patch.object(delta_requirement, "dedup_items", return_value=([story("US-1")], [])):
        out = delta_requirement.run({"user_stories": [story("US-1")]}, STAGE)
    assert out == {"user_stories_existing": []}


def test_node_noop_without_items_or_existing_key():
    with patch.object(delta_requirement, "dedup_items") as d:
        assert delta_requirement.run({"user_stories": []}, STAGE) == {}
        assert delta_requirement.run({"user_stories": [story("US-1")]}, {**STAGE, "existing_key": None}) == {}
    d.assert_not_called()


def test_node_continues_without_llm():
    with patch.object(delta_requirement, "get_llm_client", side_effect=RuntimeError("x")), \
         patch.object(delta_requirement, "dedup_items", return_value=([story("US-1")], [])) as d:
        delta_requirement.run({"user_stories": [story("US-1")]}, STAGE)
    assert d.call_args.kwargs["llm"] is None


# ── embeddings client ─────────────────────────────────────────────────────────

def _emb_response(n, start=0):
    return MagicMock(data=[MagicMock(index=i, embedding=[float(start + i)]) for i in reversed(range(n))])


def test_embed_texts_batches_and_preserves_order():
    client = MagicMock()
    client.embeddings.create.side_effect = lambda model, input: _emb_response(len(input))
    with patch.object(embeddings, "_get_client", return_value=client):
        out = embeddings.embed_texts([f"t{i}" for i in range(embeddings.BATCH_SIZE + 3)])
    assert client.embeddings.create.call_count == 2
    assert len(out) == embeddings.BATCH_SIZE + 3
    assert out[0] == [0.0] and out[1] == [1.0]  # response was reversed; order restored


def test_embed_texts_retries_rate_limit_then_succeeds():
    from openai import RateLimitError
    client = MagicMock()
    err = RateLimitError("slow down", response=MagicMock(status_code=429), body=None)
    client.embeddings.create.side_effect = [err, err, _emb_response(1)]
    with patch.object(embeddings, "_get_client", return_value=client), \
         patch.object(embeddings.time, "sleep") as sleep:
        out = embeddings.embed_texts(["a"])
    assert out == [[0.0]]
    assert [c.args[0] for c in sleep.call_args_list] == [1.0, 2.0]  # exponential backoff


def test_embed_texts_gives_up_after_max_retries():
    from openai import RateLimitError
    client = MagicMock()
    client.embeddings.create.side_effect = RateLimitError("x", response=MagicMock(status_code=429), body=None)
    with patch.object(embeddings, "_get_client", return_value=client), \
         patch.object(embeddings.time, "sleep"):
        with pytest.raises(RateLimitError):
            embeddings.embed_texts(["a"])
    assert client.embeddings.create.call_count == embeddings.MAX_RETRIES + 1


def test_embed_texts_does_not_retry_other_errors():
    client = MagicMock()
    client.embeddings.create.side_effect = ValueError("bad key")
    with patch.object(embeddings, "_get_client", return_value=client):
        with pytest.raises(ValueError):
            embeddings.embed_texts(["a"])
    assert client.embeddings.create.call_count == 1
