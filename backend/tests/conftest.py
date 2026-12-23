"""Shared pytest setup: make src/ importable."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _local_mode_without_database(monkeypatch):
    """Tests run in local mode (no accounts) and never touch the usage / billing tables."""
    from config import settings

    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr("tools.usage.init_table", lambda: None)
    monkeypatch.setattr("tools.billing.init_table", lambda: None)
