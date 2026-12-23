"""Centralised logging setup.

Call setup_logging() once at application startup.
All loggers in the app inherit this configuration automatically.

Log files:
  logs/backend.log       — rotating, 10 MB max, 5 backups kept (LOG_TO_FILE=false turns it off)
  stdout                 — same content, for docker / terminal visibility

Containers and hosted platforms collect stdout, so the Docker image sets LOG_TO_FILE=false; the
file is also skipped, with a note on the console, when the log folder cannot be created.

Format:
  2026-12-22 14:05:01,123 | INFO  | agents.feature_to_story | Generated 5 user stories
"""

import logging
import logging.handlers
import os
from pathlib import Path


LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
LOG_FILE = LOG_DIR / "backend.log"

FMT = "%(asctime)s | %(levelname)-5s | %(name)s | %(message)s"
DATE_FMT = "%Y-%m-%d %H:%M:%S"


def _file_logging_wanted() -> bool:
    return os.environ.get("LOG_TO_FILE", "true").strip().lower() not in ("0", "false", "no", "off")


def _file_handler():
    """The rotating file handler, or None when file logging is off or the folder is not writable."""
    if not _file_logging_wanted():
        return None
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        return logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
        )
    except OSError as exc:
        print(f"logging | file logging disabled, cannot write {LOG_FILE}: {exc}")  # noqa: T201
        return None


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Avoid adding duplicate handlers if called more than once
    if root.handlers:
        return

    formatter = logging.Formatter(FMT, datefmt=DATE_FMT)

    # Rotating file handler — 10 MB per file, keep 5 backups
    file_handler = _file_handler()
    if file_handler:
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    # Console handler — same format for terminal/docker
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    # Quiet noisy third-party loggers
    for noisy in ("httpx", "httpcore", "openai", "psycopg", "psycopg_pool"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    logging.getLogger(__name__).info(
        "Logging initialised — file: %s, level: %s", LOG_FILE if file_handler else "off (stdout only)", level.upper()
    )
