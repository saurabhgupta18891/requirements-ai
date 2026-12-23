"""File logging is optional so the API can run in a read-only container."""

import logging
from pathlib import Path

import pytest

import logging_config


def setup_on_private_root(monkeypatch):
    """Run setup_logging against a private root logger (pytest's own capture handlers sit on the real one)."""
    root = logging.Logger("test-root")
    real_get_logger = logging.getLogger
    with monkeypatch.context() as m:
        m.setattr(logging_config.logging, "getLogger", lambda name=None: root if name is None else real_get_logger(name))
        logging_config.setup_logging()
    return root


def kinds(root):
    return sorted(type(h).__name__ for h in root.handlers)


def test_logs_to_console_and_file_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("LOG_TO_FILE", raising=False)
    monkeypatch.setattr(logging_config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(logging_config, "LOG_FILE", tmp_path / "logs" / "backend.log")
    root = setup_on_private_root(monkeypatch)
    assert kinds(root) == ["RotatingFileHandler", "StreamHandler"]
    assert (tmp_path / "logs" / "backend.log").exists()


@pytest.mark.parametrize("value", ["false", "0", "no", "OFF", " False "])
def test_log_to_file_can_be_switched_off(monkeypatch, tmp_path, value):
    monkeypatch.setenv("LOG_TO_FILE", value)
    monkeypatch.setattr(logging_config, "LOG_DIR", tmp_path / "logs")
    root = setup_on_private_root(monkeypatch)
    assert kinds(root) == ["StreamHandler"]
    assert not (tmp_path / "logs").exists()


def test_an_unwritable_log_folder_does_not_stop_the_server(monkeypatch, tmp_path, capsys):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")                                   # a file where the log folder should go
    monkeypatch.delenv("LOG_TO_FILE", raising=False)
    monkeypatch.setattr(logging_config, "LOG_DIR", Path(blocker) / "logs")
    monkeypatch.setattr(logging_config, "LOG_FILE", Path(blocker) / "logs" / "backend.log")
    root = setup_on_private_root(monkeypatch)
    assert kinds(root) == ["StreamHandler"]
    assert "file logging disabled" in capsys.readouterr().out
