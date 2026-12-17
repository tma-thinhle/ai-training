"""Check opt-in, target and cleanup guards with mocks; never connect to PostgreSQL."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import psycopg
import pytest

from week4.integration import support


def target(**changes):
    return {"database_name": "w4_test_training", "schema_exists": False,
            "vector_version": "0.8.0", "vector_schema": "public", "schema_marker": None, **changes}


def harness(row=None):
    state = target() if row is None else row
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False
    connection.execute.return_value.fetchone.return_value = state
    connector = Mock(return_value=connection)
    instance = support.IntegrationDatabase("postgresql://dummy:private-test-value@localhost/w4_test_training",
                                           connector=connector)
    return instance, connection, connector, state


def test_disabled_checks_do_not_even_read_a_connection_setting(monkeypatch):
    environment = Mock()
    environment.get.side_effect = AssertionError("Do not read settings")
    monkeypatch.setattr(support, "os", SimpleNamespace(environ=environment))
    assert support.test_database_url(False) is None
    environment.get.assert_not_called()


def test_application_url_is_never_a_fallback(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://dummy:unused@localhost/application")
    monkeypatch.delenv("WEEK4_TEST_DATABASE_URL", raising=False)
    with pytest.raises(support.TestDatabaseError, match="explicitly"):
        support.test_database_url(True)


@pytest.mark.parametrize("changes", [
    {"database_name": "application"}, {"database_name": "w4_test_"},
    {"vector_version": None}, {"vector_schema": "other_schema"}, {"schema_exists": None},
])
def test_wrong_or_unverifiable_target_is_rejected_before_any_ddl(changes):
    instance, connection, _, _ = harness(target(**changes))
    with pytest.raises(support.TestDatabaseError):
        instance.setup()
    assert [call.args[0] for call in connection.execute.call_args_list] == [support.TARGET_SQL]
    assert instance.created is False


def test_existing_week4_schema_is_not_reset_or_dropped():
    instance, connection, connector, _ = harness(target(schema_exists=True))
    with pytest.raises(support.TestDatabaseError, match="not be reset"):
        instance.setup()
    instance.cleanup()
    connector.assert_called_once()
    assert connection.execute.call_count == 1


def test_setup_claims_ownership_only_after_successful_commit():
    instance, connection, _, _ = harness()
    instance.setup()
    calls = connection.execute.call_args_list
    assert calls[0].args[0] == support.TARGET_SQL
    assert calls[1].args[0] == "CREATE SCHEMA week4"
    assert "CREATE TABLE IF NOT EXISTS week4.documents" in calls[2].args[0]
    assert calls[2].kwargs == {"prepare": False}
    assert instance.created and instance.database_name == "w4_test_training"
    connection.__exit__.assert_called_once_with(None, None, None)


def test_failed_schema_creation_never_runs_cleanup_on_unowned_schema():
    instance, connection, connector, _ = harness()
    def execute(sql, *args, **kwargs):
        if isinstance(sql, str) and "CREATE TABLE" in sql:
            raise psycopg.ProgrammingError("Synthetic DDL failure")
        return connection.execute.return_value
    connection.execute.side_effect = execute
    with pytest.raises(psycopg.ProgrammingError):
        instance.setup()
    assert instance.created is False
    instance.cleanup()
    connector.assert_called_once()


@pytest.mark.parametrize("change", ["marker", "database", "missing_schema"])
def test_cleanup_refuses_any_target_it_cannot_prove_it_created(change):
    instance, connection, _, state = harness()
    instance.setup()
    state.update(schema_exists=True, schema_marker=instance.marker)
    if change == "marker":
        state["schema_marker"] = "another-owner"
    elif change == "database":
        state["database_name"] = "w4_test_other"
    else:
        state["schema_exists"] = False
    connection.execute.reset_mock()
    with pytest.raises(support.TestDatabaseError, match="ownership"):
        instance.cleanup()
    assert [call.args[0] for call in connection.execute.call_args_list] == [support.TARGET_SQL]


def test_cleanup_drops_only_the_verified_owned_test_schema():
    instance, connection, _, state = harness()
    instance.setup()
    state.update(schema_exists=True, schema_marker=instance.marker)
    connection.execute.reset_mock()
    instance.cleanup()
    assert [call.args[0] for call in connection.execute.call_args_list] == [
        support.TARGET_SQL, "DROP SCHEMA week4 CASCADE"]
    assert instance.created is False


def test_uncreated_fixture_does_no_cleanup_work():
    instance, _, connector, _ = harness()
    instance.cleanup()
    connector.assert_not_called()


def test_connection_failure_and_object_repr_do_not_expose_test_url():
    connector = Mock(side_effect=psycopg.OperationalError("private-test-value"))
    instance = support.IntegrationDatabase("postgresql://private-test-value", connector=connector)
    with pytest.raises(support.TestDatabaseError) as caught:
        instance.connect()
    assert "private-test-value" not in str(caught.value)
    assert "private-test-value" not in repr(instance)
