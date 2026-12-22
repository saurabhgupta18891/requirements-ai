"""LLM client factory — returns an alias-bound client via LiteLLM or direct OpenAI."""

import json
import logging
from typing import Any, Dict, List, Optional

from openai import OpenAI

from config import settings

logger = logging.getLogger(__name__)


def get_llm_client(model_alias: Optional[str] = None) -> "LLMClient":
    alias = model_alias or settings.llm_default_model
    if alias not in settings.allowed_models_list:
        raise ValueError(f"Model '{alias}' is not in the allowed list: {settings.allowed_models_list}")
    return LLMClient(alias)


class LLMClient:
    def __init__(self, model: str):
        self.model = model
        base_url = settings.litellm_base_url or None
        api_key = settings.litellm_master_key or "sk-placeholder"
        self._client = OpenAI(base_url=base_url, api_key=api_key)

    def call(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> str:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""


def parse_llm_json_response(raw: str) -> List[Dict[str, Any]]:
    """Extract a JSON array from an LLM response, handling markdown code fences."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop the opening fence line and closing fence
        inner = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        text = inner.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            # Some models wrap in {"requirements": [...]}
            for key in ("requirements", "items", "results", "output"):
                if key in parsed and isinstance(parsed[key], list):
                    return parsed[key]
        return [parsed]
    except json.JSONDecodeError:
        logger.warning("Failed to parse LLM JSON response: %.200s", raw)
        return []
