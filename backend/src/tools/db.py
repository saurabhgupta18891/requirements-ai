"""Shared PostgreSQL connection helper for the newer stores."""

from contextlib import contextmanager

import psycopg2

from config import settings


def _connect():
    return psycopg2.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        sslmode=settings.db_sslmode,
    )


@contextmanager
def connect():
    """A connection that commits on success, rolls back on error, and is always closed."""
    conn = _connect()
    try:
        with conn:  # commit / rollback
            yield conn
    finally:
        conn.close()
