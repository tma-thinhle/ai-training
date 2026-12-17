"""Exercise HTTP parsing through real token rules with mocked PostgreSQL only."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from unittest.mock import MagicMock, Mock

from fastapi.testclient import TestClient
import psycopg
import pytest

from week4 import api
from week4.infra import database

# Public dummy values; no tokens are issued or saved in a running database.
DUMMY_TOKEN = "A" * 43
TOKEN_HASH = sha256(DUMMY_TOKEN.encode("ascii")).hexdigest()
BEARER_HEADER = {"Authorization": f"Bearer {DUMMY_TOKEN}"}


@pytest.fixture
def http_setup(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {
        "user_id": "linh", "token_hash": TOKEN_HASH, "is_active": True,
        "expires_at": datetime.now(timezone.utc) + timedelta(days=1), "revoked_at": None,
    }
    connector = Mock(return_value=connection)
    monkeypatch.setattr(database, "connect_database", connector)
    with TestClient(api.app) as http:
        yield http, connector, connection, cursor


def test_me_returns_only_trusted_user_id_and_sends_hash_to_database(http_setup):
    http, connector, connection, cursor = http_setup
    response = http.get(
        "/me?user_id=attacker",
        headers={**BEARER_HEADER, "X-User-ID": "attacker", "X-Allowed-Project": "BETA"},
    )
    assert response.status_code == 200
    assert response.json() == {"user_id": "linh"}
    assert cursor.execute.call_args.args[1] == (TOKEN_HASH,)
    assert DUMMY_TOKEN not in response.text and TOKEN_HASH not in response.text
    connection.__exit__.assert_called_once()


@pytest.mark.parametrize("header", [None, "", "Basic example", "Bearer", "Bearer ",
                                    "Bearer short", "Bearer " + "!" * 43,
                                    f"Bearer {DUMMY_TOKEN} extra"])
def test_missing_or_malformed_credentials_stop_before_database(http_setup, header):
    http, connector, connection, cursor = http_setup
    response = http.get("/me", headers={} if header is None else {"Authorization": header})
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or inactive token."}
    assert response.headers["www-authenticate"] == "Bearer"
    connector.assert_not_called()


@pytest.mark.parametrize("state", ["missing", "disabled", "expired", "revoked", "mismatched"])
def test_unusable_credentials_have_same_public_rejection(http_setup, state):
    http, connector, connection, cursor = http_setup
    row = cursor.fetchone.return_value
    if state == "missing":
        cursor.fetchone.return_value = None
    elif state == "disabled":
        row["is_active"] = False
    elif state == "expired":
        row["expires_at"] = datetime.now(timezone.utc) - timedelta(days=1)
    elif state == "revoked":
        row["revoked_at"] = datetime.now(timezone.utc)
    else:
        row["token_hash"] = sha256(("B" * 43).encode("ascii")).hexdigest()
    response = http.get("/me", headers=BEARER_HEADER)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or inactive token."}
    assert response.headers["www-authenticate"] == "Bearer"
    connection.__exit__.assert_called_once()


@pytest.mark.parametrize("change", ["revoke", "disable"])
def test_next_request_observes_revocation_or_account_deactivation(http_setup, change):
    http, connector, connection, cursor = http_setup
    assert http.get("/me", headers=BEARER_HEADER).status_code == 200
    if change == "revoke":
        cursor.fetchone.return_value["revoked_at"] = datetime.now(timezone.utc)
    else:
        cursor.fetchone.return_value["is_active"] = False
    assert http.get("/me", headers=BEARER_HEADER).status_code == 401
    assert connector.call_count == 2


@pytest.mark.parametrize("failure", ["configuration", "connection", "query", "record", "close"])
def test_backend_failures_are_unavailable_not_invalid_credentials(http_setup, failure):
    http, connector, connection, cursor = http_setup
    private_detail = "private-connection-detail"
    if failure == "configuration":
        connector.side_effect = database.DatabaseConfigurationError(private_detail)
    elif failure == "connection":
        connector.side_effect = database.DatabaseConnectionError(private_detail)
    elif failure == "query":
        cursor.execute.side_effect = psycopg.OperationalError(private_detail)
    elif failure == "record":
        cursor.fetchone.return_value["expires_at"] = "not-a-datetime"
    else:
        connection.__exit__.side_effect = psycopg.OperationalError(private_detail)
    response = http.get("/me", headers=BEARER_HEADER)
    assert response.status_code == 503
    assert response.json() == {"detail": "Authentication service is unavailable."}
    assert private_detail not in response.text
    assert "www-authenticate" not in response.headers


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_me_has_no_write_route(http_setup, method):
    http, connector, connection, cursor = http_setup
    response = http.request(method, "/me", headers=BEARER_HEADER)
    assert response.status_code == 405
    connector.assert_not_called()
