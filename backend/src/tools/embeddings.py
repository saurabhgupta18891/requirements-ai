"""Text embeddings via an OpenAI-compatible endpoint (LiteLLM proxy or OpenAI)."""

import logging
import time
from typing import List, Optional

from openai import OpenAI, RateLimitError

from config import settings

logger = logging.getLogger(__name__)

BATCH_SIZE = 64
MAX_RETRIES = 4
_BASE_DELAY_S = 1.0

_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            base_url=settings.litellm_base_url or None,
            api_key=settings.litellm_master_key or "sk-placeholder",
        )
    return _client


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Embed texts in batches, retrying rate-limit errors with exponential backoff.

    Returns vectors in input order. Raises on non-rate-limit errors or after
    MAX_RETRIES rate-limit failures so callers can degrade gracefully.
    """
    client = _get_client()
    vectors: List[List[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = [t if t.strip() else " " for t in texts[start : start + BATCH_SIZE]]
        for attempt in range(MAX_RETRIES + 1):
            try:
                resp = client.embeddings.create(model=settings.embeddings_model, input=batch)
                break
            except RateLimitError:
                if attempt == MAX_RETRIES:
                    raise
                delay = _BASE_DELAY_S * (2 ** attempt)
                logger.warning("embeddings: rate limited, retrying in %.1fs", delay)
                time.sleep(delay)
        ordered = sorted(resp.data, key=lambda d: d.index)
        vectors.extend([d.embedding for d in ordered])
    return vectors
