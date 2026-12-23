"""Embed backend/seed/corpus.json into the requirement_embeddings table.

Usage (from repo root):  make seed-corpus
Requires: PostgreSQL with pgvector running, and an embeddings API key in backend/.env.
Idempotent: re-running refreshes the same rows.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tools.embeddings import embed_texts  # noqa: E402
from tools.requirement_dedup import init_table, upsert_corpus  # noqa: E402

CORPUS_PATH = Path(__file__).resolve().parent.parent / "seed" / "corpus.json"


def main() -> None:
    rows = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    init_table()
    vectors = embed_texts([f"{r['title']}\n{r.get('description', '')}" for r in rows])
    n = upsert_corpus(rows, vectors, source="corpus")
    print(f"Seeded {n} requirements into requirement_embeddings")


if __name__ == "__main__":
    main()
