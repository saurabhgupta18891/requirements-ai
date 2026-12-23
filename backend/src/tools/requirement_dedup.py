"""Two-step duplicate detection for generated requirements.

Step 1 — embedding search: cosine top-K against `requirement_embeddings` (pgvector).
Step 2 — LLM verification of the best candidate above the similarity threshold.

Graceful degradation:
  * embedding call fails        -> every item is kept as new
  * vector search fails         -> that item is kept as new
  * LLM verification fails      -> embedding similarity alone decides
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import psycopg2
from pydantic import BaseModel

from config import settings
from tools.embeddings import embed_texts
from tools.llm import parse_llm_json_response
from tools.models import ExistingMatch, Requirement

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS requirement_embeddings (
    id              BIGSERIAL PRIMARY KEY,
    requirement_id  TEXT NOT NULL,
    level           TEXT NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    source          TEXT NOT NULL DEFAULT 'corpus',
    embedding       vector({settings.embeddings_dim}) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (source, level, requirement_id)
);
CREATE INDEX IF NOT EXISTS requirement_embeddings_level_idx ON requirement_embeddings (level);
"""

VERIFY_SYSTEM_PROMPT = """You decide whether two software requirements are duplicates.
They are duplicates if they ask for the same capability/behaviour for the same actor, even
if worded differently. They are NOT duplicates if one is a narrower, broader or different
variant that would need separate work.

Respond ONLY with a JSON object:
{"is_duplicate": true|false, "confidence": <0.0-1.0>, "reason": "<one sentence>"}
"""


class DedupVerdict(BaseModel):
    is_duplicate: bool
    confidence: float = 0.0
    reason: str = ""


class Candidate(BaseModel):
    requirement_id: str
    title: str
    description: str
    similarity: float


def _conn():
    return psycopg2.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        sslmode=settings.db_sslmode,
    )


def _vec_literal(vec: List[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


def _embed_text(item: Requirement) -> str:
    return f"{item.title}\n{item.description}"


def init_table() -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)
        conn.commit()


def upsert_corpus(rows: List[Dict[str, Any]], vectors: List[List[float]], source: str = "corpus") -> int:
    """Insert/refresh existing requirements (dicts with id, level, title, description)."""
    with _conn() as conn:
        with conn.cursor() as cur:
            for row, vec in zip(rows, vectors, strict=False):
                cur.execute(
                    """
                    INSERT INTO requirement_embeddings
                        (requirement_id, level, title, description, source, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s::vector)
                    ON CONFLICT (source, level, requirement_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        description = EXCLUDED.description,
                        embedding = EXCLUDED.embedding
                    """,
                    (row["id"], row["level"], row["title"], row.get("description", ""), source, _vec_literal(vec)),
                )
        conn.commit()
    return len(rows)


def find_candidates(embedding: List[float], level: str, top_k: int) -> List[Candidate]:
    """Cosine top-K among existing requirements of the same level."""
    vec = _vec_literal(embedding)
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT requirement_id, title, description,
                       1 - (embedding <=> %s::vector) AS similarity
                FROM requirement_embeddings
                WHERE level = %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (vec, level, vec, top_k),
            )
            rows = cur.fetchall()
    return [Candidate(requirement_id=r[0], title=r[1], description=r[2], similarity=float(r[3])) for r in rows]


def verify_similarity(llm: Any, item: Requirement, candidate: Candidate) -> DedupVerdict:
    """Ask the LLM whether `item` duplicates `candidate`. Raises if the answer is unusable."""
    user = (
        f"NEW requirement:\nTitle: {item.title}\nDescription: {item.description}\n\n"
        f"EXISTING requirement [{candidate.requirement_id}]:\n"
        f"Title: {candidate.title}\nDescription: {candidate.description}\n"
    )
    parsed = parse_llm_json_response(llm.call(VERIFY_SYSTEM_PROMPT, user, temperature=0.0, max_tokens=300))
    if not parsed or not isinstance(parsed[0], dict):
        raise ValueError("unparseable dedup verdict")
    return DedupVerdict(**parsed[0])


def dedup_items(
    items: List[Requirement],
    level: str,
    threshold: Optional[float] = None,
    llm: Any = None,
    top_k: Optional[int] = None,
) -> Tuple[List[Requirement], List[ExistingMatch]]:
    """Split `items` into (new_items, matches_with_existing)."""
    if not items:
        return [], []
    threshold = settings.dedup_similarity_threshold if threshold is None else threshold
    top_k = top_k or settings.dedup_top_k

    try:
        vectors = embed_texts([_embed_text(i) for i in items])
    except Exception as exc:
        logger.warning("dedup[%s]: embedding failed, keeping all %d items as new: %s", level, len(items), exc)
        return list(items), []

    new_items: List[Requirement] = []
    matches: List[ExistingMatch] = []
    for item, vec in zip(items, vectors, strict=False):
        try:
            candidates = find_candidates(vec, level, top_k)
        except Exception as exc:
            logger.warning("dedup[%s]: vector search failed for %s, keeping as new: %s", level, item.id, exc)
            new_items.append(item)
            continue

        best = next((c for c in candidates if c.similarity >= threshold), None)
        if best is None:
            top = candidates[0] if candidates else None
            logger.debug(
                "dedup[%s]: %s kept as new (closest=%s sim=%s < threshold %.2f)",
                level, item.id, top.requirement_id if top else None,
                f"{top.similarity:.3f}" if top else None, threshold,
            )
            new_items.append(item)
            continue

        is_dup = True
        if llm is not None:
            try:
                verdict = verify_similarity(llm, item, best)
                is_dup = verdict.is_duplicate
                logger.info(
                    "dedup[%s]: %s vs %s sim=%.3f -> LLM duplicate=%s (%s)",
                    level, item.id, best.requirement_id, best.similarity, is_dup, verdict.reason,
                )
            except Exception as exc:
                logger.warning("dedup[%s]: LLM verify failed for %s, using embedding only: %s", level, item.id, exc)

        if is_dup:
            matches.append(
                ExistingMatch(
                    level=level,
                    generated_id=item.id,
                    generated_title=item.title,
                    generated_description=item.description,
                    existing_id=best.requirement_id,
                    existing_title=best.title,
                    similarity=best.similarity,
                )
            )
        else:
            new_items.append(item)

    logger.info("dedup[%s]: %d new, %d duplicates of existing", level, len(new_items), len(matches))
    return new_items, matches
