"""Prepare an empty (or existing) PostgreSQL database for RequirementsAI. Safe to run repeatedly.

    python scripts/setup_db.py            # create extension, tables, LangGraph checkpoint tables; verify
    python scripts/setup_db.py --check    # only verify, change nothing
    python scripts/setup_db.py --seed     # also embed the example requirements used for duplicate detection
                                          # (needs the LLM / embeddings key in the environment)

Connection settings come from the same DB_* environment variables as the API (DB_SSLMODE=require for
Supabase). From the repo root with a local .env:  cd backend && PYTHONPATH=src python scripts/setup_db.py
"""

import argparse
import sys
from pathlib import Path
from typing import Iterable, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config import settings  # noqa: E402
from tools.db import connect  # noqa: E402

INIT_SQL = Path(__file__).resolve().parent.parent / "init-db.sql"

# Every table the running API reads or writes.
EXPECTED_TABLES = (
    "user_sessions",
    "runs",
    "review_records",
    "requirement_embeddings",
    "usage_events",
    "subscriptions",
    # LangGraph PostgresSaver
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
)


def missing_tables(existing: Iterable[str]) -> List[str]:
    present = set(existing)
    return [t for t in EXPECTED_TABLES if t not in present]


def has_extension(name: str) -> bool:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_extension WHERE extname = %s", (name,))
        return cur.fetchone() is not None


def existing_tables() -> List[str]:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = ANY (current_schemas(false))")
        return [r[0] for r in cur.fetchall()]


def create_everything() -> None:
    from langgraph.checkpoint.postgres import PostgresSaver

    from tools import billing, requirement_dedup, review_store, run_store, session_store, usage

    with connect() as conn, conn.cursor() as cur:
        cur.execute(INIT_SQL.read_text(encoding="utf-8"))  # pgvector extension + column / index upgrades

    session_store.init_tables()
    run_store.init_table()
    review_store.init_table()
    usage.init_table()
    billing.init_table()
    requirement_dedup.init_table()

    with PostgresSaver.from_conn_string(settings.database_url) as saver:
        saver.setup()


def seed() -> None:
    import runpy

    runpy.run_path(str(Path(__file__).resolve().parent / "seed_corpus.py"), run_name="__main__")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only verify the database, change nothing")
    parser.add_argument("--seed", action="store_true", help="also embed the example corpus (needs the LLM key)")
    args = parser.parse_args(argv)

    target = f"{settings.db_user}@{settings.db_host}:{settings.db_port}/{settings.db_name} (sslmode={settings.db_sslmode})"
    print(f"Database: {target}")

    if not args.check:
        create_everything()
        print("Created extension, tables and checkpoint tables.")
        if args.seed:
            seed()

    vector = has_extension("vector")
    missing = missing_tables(existing_tables())
    print(f"pgvector extension: {'ok' if vector else 'MISSING'}")
    print("tables: " + ("all present" if not missing else "MISSING " + ", ".join(missing)))
    ok = vector and not missing
    print("READY" if ok else "NOT READY")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
