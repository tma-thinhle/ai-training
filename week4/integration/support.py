"""Own one fresh test schema in an explicitly selected disposable database."""

import os
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from week4.infra.database import SCHEMA_PATH

TARGET_SQL = """
SELECT current_database() AS database_name,
       EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'week4') AS schema_exists,
       (SELECT extversion FROM pg_extension WHERE extname = 'vector') AS vector_version,
       (SELECT n.nspname FROM pg_extension AS e JOIN pg_namespace AS n ON n.oid = e.extnamespace
        WHERE e.extname = 'vector') AS vector_schema,
       (SELECT obj_description(oid, 'pg_namespace') FROM pg_namespace WHERE nspname = 'week4') AS schema_marker
"""


class TestDatabaseError(RuntimeError):
    __test__ = False


def test_database_url(enabled: bool) -> str | None:
    if not enabled:
        return None
    value = os.environ.get("WEEK4_TEST_DATABASE_URL")
    if not isinstance(value, str) or not value.strip():
        raise TestDatabaseError("Set WEEK4_TEST_DATABASE_URL explicitly; application settings are not used.")
    return value.strip()


def validate_target(row: dict) -> None:
    name = row.get("database_name")
    if not isinstance(name, str) or not name.startswith("w4_test_") or len(name) <= len("w4_test_"):
        raise TestDatabaseError("Integration checks require a disposable database named w4_test_*.")
    if not row.get("vector_version") or row.get("vector_schema") != "public":
        raise TestDatabaseError("Install pgvector in the disposable database's public schema first.")
    if type(row.get("schema_exists")) is not bool:
        raise TestDatabaseError("Could not verify test-schema state.")


class IntegrationDatabase:
    def __init__(self, dsn: str, *, connector=None):
        self._dsn = dsn
        self._connector = psycopg.connect if connector is None else connector
        self.marker = "week4-integration:" + uuid4().hex
        self.database_name = None
        self.created = False

    def __repr__(self) -> str:
        return f"IntegrationDatabase(created={self.created})"

    def connect(self):
        try:
            return self._connector(self._dsn, connect_timeout=10, application_name="week4-integration",
                row_factory=dict_row, options="-c search_path=public -c statement_timeout=10000 -c lock_timeout=5000")
        except psycopg.Error:
            raise TestDatabaseError("Integration database connection failed; connection details suppressed.") from None

    def setup(self) -> None:
        with self.connect() as connection:
            state = connection.execute(TARGET_SQL).fetchone()
            validate_target(state)
            if state["schema_exists"]:
                raise TestDatabaseError("The test database already has a week4 schema; it will not be reset.")
            # Exclusive CREATE also rejects a concurrent test run that won this name.
            connection.execute("CREATE SCHEMA week4")
            connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"), prepare=False)
            connection.execute(sql.SQL("COMMENT ON SCHEMA week4 IS {}").format(sql.Literal(self.marker)))
        self.database_name, self.created = state["database_name"], True

    def seed(self) -> None:
        if not self.created:
            raise TestDatabaseError("Test schema must be created before seeding.")
        with self.connect() as connection:
            for user, project in (("pg-reader-a", "ALPHA"), ("pg-reader-b", "BETA")):
                connection.execute("INSERT INTO week4.app_users (user_id) VALUES (%s)", (user,))
                connection.execute("INSERT INTO week4.projects (project_id) VALUES (%s)", (project,))
                connection.execute("INSERT INTO week4.project_memberships VALUES (%s, %s)", (user, project))

    def cleanup(self) -> None:
        if not self.created:
            return
        with self.connect() as connection:
            state = connection.execute(TARGET_SQL).fetchone()
            validate_target(state)
            if (state["database_name"] != self.database_name or state["schema_exists"] is not True
                    or state["schema_marker"] != self.marker):
                raise TestDatabaseError("Cleanup refused: schema ownership no longer matches this test.")
            connection.execute("DROP SCHEMA week4 CASCADE")
        self.created = False
