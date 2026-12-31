"""Independent PostgreSQL connection setup; no connection occurs on import."""

import os
from pathlib import Path

from dotenv import dotenv_values
import psycopg
from psycopg import Connection

from week4.infra.timing import measure

CONFIG_PATH = Path(__file__).resolve().parents[2] / ".env"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
CONNECT_TIMEOUT_SECONDS = 10


class DatabaseConfigurationError(ValueError):
    """Required database settings are missing or unreadable."""


class DatabaseConnectionError(RuntimeError):
    """A connection attempt failed; private driver details are suppressed."""


def connect_database() -> Connection:
    """Open a new connection; the caller must close it, normally with a with block.

    Process DATABASE_URL wins, including an explicitly empty value (which fails).
    Otherwise read the root .env without changing the process environment. Treat
    its URL literally: ${...} substitutions are not performed. Never print it.
    This opens no tunnel, creates no tables and executes no application SQL.
    """
    database_url = os.environ.get("DATABASE_URL")
    if database_url is None:
        try:
            database_url = dotenv_values(CONFIG_PATH, interpolate=False).get("DATABASE_URL")
        except (OSError, UnicodeError):
            raise DatabaseConfigurationError("Database settings could not be read.") from None
    if not isinstance(database_url, str) or not database_url.strip():
        raise DatabaseConfigurationError("DATABASE_URL is required.")
    try:
        with measure("db_connect"):
            return psycopg.connect(
                database_url.strip(), connect_timeout=CONNECT_TIMEOUT_SECONDS,
                application_name="week4",
            )
    except psycopg.Error:
        raise DatabaseConnectionError("PostgreSQL connection failed.") from None
