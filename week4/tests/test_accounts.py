"""Credential and transaction boundaries; SQL is mocked, password hashing is real."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock

import psycopg
import pytest

from week4 import accounts, admin, auth, run
from week4.infra import database

PASSWORD = "public-test-password"


@pytest.fixture
def sql(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False
    cursor = connection.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(database, "connect_database", Mock(return_value=connection))
    return connection, cursor


def test_password_hashes_are_salted_and_verify_without_storing_plaintext():
    first, second = accounts.hash_password(PASSWORD), accounts.hash_password(PASSWORD)
    assert first != second
    assert first.startswith("$argon2id$") and PASSWORD not in first
    assert accounts.verify_password(PASSWORD, first)
    assert not accounts.verify_password("wrong-password", first)
    assert not accounts.verify_password(PASSWORD, None)
    assert not accounts.verify_password(PASSWORD, "invalid-hash")


def test_signup_saves_membership_and_only_hashed_credentials_in_one_transaction(sql):
    connection, cursor = sql
    cursor.fetchone.side_effect = [None, {"project_id": "ALPHA"}]
    before = datetime.now(timezone.utc)
    session = accounts.signup("demo", PASSWORD, "ALPHA")
    after = datetime.now(timezone.utc)
    calls = cursor.execute.call_args_list
    stored_hash = calls[2].args[1][1]
    assert accounts.verify_password(PASSWORD, stored_hash)
    assert calls[3].args[1] == ("demo", "ALPHA")
    assert calls[4].args[1] == (auth.hash_token(session.access_token), "demo", session.expires_at)
    assert session.project_ids == ("ALPHA",)
    assert before + timedelta(hours=6) <= session.expires_at <= after + timedelta(hours=6)
    assert PASSWORD not in str(calls) and session.access_token not in str(calls)
    assert session.access_token not in repr(session)
    connection.__exit__.assert_called_once_with(None, None, None)


@pytest.mark.parametrize("reason", ["duplicate", "project", "concurrent_duplicate"])
def test_signup_rejects_invalid_target_without_issuing_token(sql, reason):
    connection, cursor = sql
    if reason == "duplicate":
        cursor.fetchone.return_value = {"user_id": "demo"}
        expected = accounts.UserExistsError
    elif reason == "project":
        cursor.fetchone.side_effect = [None, None]
        expected = accounts.UnknownProjectError
    else:
        cursor.fetchone.side_effect = [None, {"project_id": "ALPHA"}]
        cursor.execute.side_effect = [None, None, psycopg.errors.UniqueViolation()]
        expected = accounts.UserExistsError
    with pytest.raises(expected):
        accounts.signup("demo", PASSWORD, "ALPHA")
    assert all("INSERT INTO week4.access_tokens" not in call.args[0]
               for call in cursor.execute.call_args_list)
    assert connection.__exit__.call_args.args[0] is expected


@pytest.mark.parametrize("failure", ["token_insert", "commit"])
def test_failed_signup_does_not_return_an_uncommitted_session(sql, failure):
    connection, cursor = sql
    cursor.fetchone.side_effect = [None, {"project_id": "ALPHA"}]
    if failure == "token_insert":
        cursor.execute.side_effect = [None, None, None, None, psycopg.OperationalError()]
    else:
        connection.__exit__.side_effect = psycopg.OperationalError()
    with pytest.raises(psycopg.OperationalError):
        accounts.signup("demo", PASSWORD, "ALPHA")


@pytest.mark.parametrize("state", ["valid", "wrong", "missing", "inactive", "no_password"])
def test_login_issues_new_session_only_for_active_matching_credentials(sql, state):
    connection, cursor = sql
    row = {"user_id": "demo", "password_hash": accounts.hash_password(PASSWORD), "is_active": True}
    if state == "missing":
        row = None
    elif state == "inactive":
        row["is_active"] = False
    elif state == "no_password":
        row["password_hash"] = None
    cursor.fetchone.return_value = row
    cursor.fetchall.return_value = [{"project_id": "ALPHA"}, {"project_id": "BETA"}]
    if state == "valid":
        session = accounts.login("demo", PASSWORD)
        assert session.user_id == "demo" and session.project_ids == ("ALPHA", "BETA")
        assert cursor.execute.call_args.args[1][0] == auth.hash_token(session.access_token)
        connection.__exit__.assert_called_once_with(None, None, None)
    else:
        with pytest.raises(accounts.InvalidCredentialsError, match="Invalid user ID or password"):
            accounts.login("demo", "wrong-password" if state == "wrong" else PASSWORD)
        assert cursor.execute.call_count == 1


def test_logout_targets_only_the_current_users_presented_token(sql):
    _, cursor = sql
    token = "A" * 43
    accounts.logout("demo", token)
    query, params = cursor.execute.call_args.args
    assert "token_hash = %s AND user_id = %s AND revoked_at IS NULL" in query
    assert params == (auth.hash_token(token), "demo") and token not in str(params)


def test_public_project_choices_expose_only_ids(sql):
    connection, cursor = sql
    cursor.fetchall.return_value = [{"project_id": "ALPHA"}, {"project_id": "BETA"}]
    assert accounts.list_projects() == ["ALPHA", "BETA"]
    assert connection.read_only is True


def test_password_migration_is_additive_and_cli_defaults_to_six_hours(sql, monkeypatch):
    connection, cursor = sql
    admin.migrate_auth()
    query = cursor.execute.call_args.args[0]
    assert "ALTER TABLE week4.app_users" in query
    assert "ADD COLUMN IF NOT EXISTS password_hash text" in query
    assert not any(word in query.upper() for word in ("DROP ", "TRUNCATE ", "DELETE ", "UPDATE "))
    connection.__exit__.assert_called_once_with(None, None, None)
    issue = Mock(return_value={"status": "mocked"})
    monkeypatch.setattr(admin, "issue_token", issue)
    assert run.main(["issue-token", "demo"]) == 0
    issue.assert_called_once_with("demo", hours=6)
