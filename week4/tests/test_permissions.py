"""Check the authorization adapter with supplied SQL results, not a live database."""

from unittest.mock import MagicMock

from psycopg import OperationalError
import pytest

from week4.auth import require_project_access


def connection_with_result(row):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = row
    return connection, cursor


@pytest.mark.parametrize("user_id,project_id,allowed", [
    ("linh", "ALPHA", True), ("linh", "GAMMA", True), ("linh", "BETA", False),
    ("minh", "BETA", True), ("minh", "ALPHA", False), ("linh", "UNKNOWN", False),
])
def test_result_allows_only_true_and_preserves_the_requested_scope(user_id, project_id, allowed):
    # These supplied booleans represent database results; the mock does not run SQL
    # or establish that joins/foreign keys work in PostgreSQL.
    connection, cursor = connection_with_result({"allowed": allowed})
    if allowed:
        assert require_project_access(connection, user_id, project_id) == project_id
    else:
        with pytest.raises(PermissionError, match="^Project access denied\\.$"):
            require_project_access(connection, user_id, project_id)
    assert cursor.execute.call_args.args[1] == (user_id, project_id)
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_membership_decision_is_fetched_again_for_each_check():
    connection, cursor = connection_with_result(None)
    cursor.fetchone.side_effect = [{"allowed": True}, {"allowed": False}]
    assert require_project_access(connection, "linh", "ALPHA") == "ALPHA"
    with pytest.raises(PermissionError):
        require_project_access(connection, "linh", "ALPHA")
    assert cursor.execute.call_count == 2


def test_sql_like_project_is_a_bound_value_and_cannot_change_the_query():
    connection, cursor = connection_with_result({"allowed": False})
    requested_project = "ALPHA' OR true --"
    with pytest.raises(PermissionError):
        require_project_access(connection, "linh", requested_project)
    sql, parameters = cursor.execute.call_args.args
    assert requested_project not in sql
    assert parameters == ("linh", requested_project)


@pytest.mark.parametrize("user_id,project_id", [
    (None, "ALPHA"), (" ", "ALPHA"), ("linh", None), ("linh", " "),
])
def test_invalid_identifiers_stop_before_database_access(user_id, project_id):
    connection, cursor = connection_with_result({"allowed": True})
    with pytest.raises(ValueError):
        require_project_access(connection, user_id, project_id)
    connection.cursor.assert_not_called()


@pytest.mark.parametrize("row", [None, {}, {"allowed": "false"}, {"allowed": 1}])
def test_invalid_backend_result_never_grants_access(row):
    connection, cursor = connection_with_result(row)
    with pytest.raises(ValueError, match="invalid data"):
        require_project_access(connection, "linh", "ALPHA")


def test_storage_failure_is_not_mislabeled_as_a_permission_denial():
    connection, cursor = connection_with_result(None)
    cursor.execute.side_effect = OperationalError("Database unavailable")
    with pytest.raises(OperationalError):
        require_project_access(connection, "linh", "ALPHA")
    cursor.fetchone.assert_not_called()
