"""The production database setup script's verification logic."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import setup_db  # noqa: E402


def test_nothing_is_missing_when_every_table_exists():
    assert setup_db.missing_tables([*setup_db.EXPECTED_TABLES, "something_else"]) == []


def test_missing_tables_are_reported_in_a_stable_order():
    present = [t for t in setup_db.EXPECTED_TABLES if t not in ("subscriptions", "runs")]
    assert setup_db.missing_tables(present) == ["runs", "subscriptions"]


def test_an_empty_database_is_missing_everything():
    assert setup_db.missing_tables([]) == list(setup_db.EXPECTED_TABLES)


def test_expected_tables_cover_every_store_in_the_api():
    import re
    src = Path(__file__).resolve().parent.parent / "src" / "tools"
    created = set()
    for path in src.glob("*.py"):
        created |= set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", path.read_text(encoding="utf-8")))
    assert created <= set(setup_db.EXPECTED_TABLES), f"setup_db does not verify: {created - set(setup_db.EXPECTED_TABLES)}"


def test_check_mode_reports_not_ready_and_changes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(setup_db, "has_extension", lambda name: False)
    monkeypatch.setattr(setup_db, "existing_tables", lambda: ["runs"])
    monkeypatch.setattr(setup_db, "create_everything", lambda: (_ for _ in ()).throw(AssertionError("must not create")))
    assert setup_db.main(["--check"]) == 1
    out = capsys.readouterr().out
    assert "pgvector extension: MISSING" in out and "NOT READY" in out and "review_records" in out


def test_ready_database_exits_zero(monkeypatch, capsys):
    monkeypatch.setattr(setup_db, "has_extension", lambda name: True)
    monkeypatch.setattr(setup_db, "existing_tables", lambda: list(setup_db.EXPECTED_TABLES))
    assert setup_db.main(["--check"]) == 0
    assert "READY" in capsys.readouterr().out


def test_setup_creates_then_verifies_and_seeds_only_on_request(monkeypatch):
    calls = []
    monkeypatch.setattr(setup_db, "create_everything", lambda: calls.append("create"))
    monkeypatch.setattr(setup_db, "seed", lambda: calls.append("seed"))
    monkeypatch.setattr(setup_db, "has_extension", lambda name: True)
    monkeypatch.setattr(setup_db, "existing_tables", lambda: list(setup_db.EXPECTED_TABLES))
    setup_db.main([])
    assert calls == ["create"]
    setup_db.main(["--seed"])
    assert calls == ["create", "create", "seed"]
