"""Local adapter checks; these do not execute the schema or joins in PostgreSQL."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from unittest.mock import MagicMock

import pytest
from psycopg import OperationalError

from week4.auth import InvalidTokenError, hash_token, verify_token, find_token_record

DUMMY_TOKEN = "A" * 43
TOKEN_HASH = sha256(DUMMY_TOKEN.encode("ascii")).hexdigest()
NOW = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)


def stored_row(**changes):
    return {
        "user_id": "linh", "token_hash": TOKEN_HASH, "is_active": True,
        "expires_at": NOW + timedelta(hours=1), "revoked_at": None, **changes,
    }


def connection_with_row(row):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = row
    return connection, cursor


def test_active_user_record_can_be_verified_without_sending_raw_token_to_sql():
    connection, cursor = connection_with_row(stored_row())
    record = find_token_record(connection, hash_token(DUMMY_TOKEN))
    assert verify_token(DUMMY_TOKEN, record, NOW) == "linh"
    assert record.expires_at == NOW + timedelta(hours=1)
    assert record.revoked_at is None
    sql, parameters = cursor.execute.call_args.args
    assert parameters == (TOKEN_HASH,)
    assert TOKEN_HASH not in sql
    assert DUMMY_TOKEN not in sql and DUMMY_TOKEN not in parameters
    # A borrowed connection remains under the caller's control.
    connection.commit.assert_not_called()
    connection.rollback.assert_not_called()
    connection.close.assert_not_called()
    connection.cursor.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize("row", [None, stored_row(is_active=False)])
def test_missing_token_or_disabled_user_cannot_authenticate(row):
    connection, cursor = connection_with_row(row)
    record = find_token_record(connection, TOKEN_HASH)
    assert record is None
    with pytest.raises(InvalidTokenError):
        verify_token(DUMMY_TOKEN, record, NOW)


@pytest.mark.parametrize("changes", [{"expires_at": NOW}, {"revoked_at": NOW}])
def test_lookup_preserves_expiry_and_revocation_for_verification(changes):
    connection, cursor = connection_with_row(stored_row(**changes))
    record = find_token_record(connection, TOKEN_HASH)
    assert record is not None
    with pytest.raises(InvalidTokenError):
        verify_token(DUMMY_TOKEN, record, NOW)


@pytest.mark.parametrize("digest", [None, "", "not-a-hash", "G" * 64])
def test_invalid_hash_stops_before_database_access(digest):
    connection, cursor = connection_with_row(None)
    with pytest.raises(ValueError, match="invalid format"):
        find_token_record(connection, digest)
    connection.cursor.assert_not_called()


def test_database_failure_is_not_reported_as_an_unknown_token():
    connection, cursor = connection_with_row(None)
    cursor.execute.side_effect = OperationalError("Database unavailable")
    with pytest.raises(OperationalError):
        find_token_record(connection, TOKEN_HASH)
    cursor.fetchone.assert_not_called()
    connection.cursor.return_value.__exit__.assert_called_once()
