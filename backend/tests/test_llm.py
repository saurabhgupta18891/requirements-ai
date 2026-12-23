"""LLM client factory and JSON response parsing."""

from unittest.mock import MagicMock, patch

import pytest

from tools import llm
from tools.llm import parse_llm_json_response


def test_parse_plain_array():
    assert parse_llm_json_response('[{"id": "A"}, {"id": "B"}]') == [{"id": "A"}, {"id": "B"}]


def test_parse_fenced_json_block():
    raw = '```json\n[{"id": "A"}]\n```'
    assert parse_llm_json_response(raw) == [{"id": "A"}]


def test_parse_fenced_block_without_closing_fence():
    raw = '```json\n[{"id": "A"}]'
    assert parse_llm_json_response(raw) == [{"id": "A"}]


@pytest.mark.parametrize("key", ["requirements", "items", "results", "output"])
def test_parse_wrapped_object(key):
    raw = '{"%s": [{"id": "A"}]}' % key
    assert parse_llm_json_response(raw) == [{"id": "A"}]


def test_parse_single_object_is_wrapped_in_list():
    assert parse_llm_json_response('{"id": "A"}') == [{"id": "A"}]


def test_parse_invalid_json_returns_empty_list():
    assert parse_llm_json_response("not json at all") == []


def test_parse_empty_string_returns_empty_list():
    assert parse_llm_json_response("") == []


def test_get_llm_client_rejects_model_not_in_allowed_list():
    with pytest.raises(ValueError, match="not in the allowed list"):
        llm.get_llm_client("some-unknown-model")


def test_get_llm_client_uses_default_model():
    with patch.object(llm, "OpenAI"):
        client = llm.get_llm_client()
    assert client.model == llm.settings.llm_default_model


def test_llm_call_sends_system_and_user_messages():
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content="hello"))
    ]
    with patch.object(llm, "OpenAI", return_value=fake_openai):
        client = llm.LLMClient("gpt-4.1")
        out = client.call("SYS", "USER", temperature=0.1, max_tokens=50)

    assert out == "hello"
    kwargs = fake_openai.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "gpt-4.1"
    assert kwargs["messages"] == [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "USER"},
    ]
    assert kwargs["temperature"] == 0.1
    assert kwargs["max_tokens"] == 50


def test_llm_call_returns_empty_string_when_content_is_none():
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content=None))
    ]
    with patch.object(llm, "OpenAI", return_value=fake_openai):
        assert llm.LLMClient("gpt-4.1").call("s", "u") == ""
