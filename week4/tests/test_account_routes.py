"""Auth HTTP contract with fake account storage; no DB or model calls."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from fastapi.testclient import TestClient
import psycopg
import pytest

from week4 import accounts, api
from week4.infra import database

PASSWORD = "public-test-password"
BODY = {"user_id": "demo", "password": PASSWORD}
TOKEN = "A" * 43


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setattr(database, "connect_database", Mock(side_effect=AssertionError("No live SQL")))
    with TestClient(api.app) as client:
        yield client
    api.app.dependency_overrides.clear()


@pytest.mark.parametrize("route", ["signup", "login"])
def test_auth_returns_session_without_password_and_disables_caching(http, monkeypatch, route):
    session = accounts.Session("demo", ("ALPHA",), TOKEN, datetime.now(timezone.utc) + timedelta(hours=6))
    service = Mock(return_value=session)
    monkeypatch.setattr(accounts, route, service)
    body = {**BODY, "project_id": "ALPHA"} if route == "signup" else BODY
    response = http.post("/" + route, json=body)
    assert response.status_code == (201 if route == "signup" else 200)
    assert response.json() == {"user_id": "demo", "project_ids": ["ALPHA"], "access_token": TOKEN,
                               "token_type": "bearer", "expires_at": session.expires_at.isoformat().replace("+00:00", "Z")}
    assert response.headers["cache-control"] == "no-store" and PASSWORD not in response.text
    service.assert_called_once_with(*(("demo", PASSWORD, "ALPHA") if route == "signup" else ("demo", PASSWORD)))


@pytest.mark.parametrize("route,error,status,detail", [
    ("signup", accounts.UserExistsError(), 409, "User ID already exists."),
    ("signup", accounts.UnknownProjectError(), 400, "Project does not exist."),
    ("login", accounts.InvalidCredentialsError(), 401, "Invalid user ID or password."),
    ("signup", psycopg.OperationalError("private-detail"), 503, "Authentication service is unavailable."),
    ("login", database.DatabaseConnectionError("private-detail"), 503, "Authentication service is unavailable."),
])
def test_account_errors_have_safe_public_responses(http, monkeypatch, route, error, status, detail):
    monkeypatch.setattr(accounts, route, Mock(side_effect=error))
    response = http.post("/" + route, json={**BODY, "project_id": "ALPHA"} if route == "signup" else BODY)
    assert response.status_code == status and response.json() == {"detail": detail}
    assert "private-detail" not in response.text and PASSWORD not in response.text


@pytest.mark.parametrize("change", ["short", "long", "number", "blank_user", "extra", "missing"])
@pytest.mark.parametrize("route", ["signup", "login"])
def test_invalid_credentials_are_rejected_without_echoing_input(http, monkeypatch, change, route):
    body = {**BODY, "project_id": "ALPHA"} if route == "signup" else dict(BODY)
    if change == "short":
        body["password"] = "short"
    elif change == "long":
        body["password"] = "x" * 129
    elif change == "number":
        body["password"] = 12345678
    elif change == "blank_user":
        body["user_id"] = "   "
    elif change == "extra":
        body["unexpected"] = PASSWORD
    else:
        del body["password"]
    service = Mock()
    monkeypatch.setattr(accounts, route, service)
    response = http.post("/" + route, json=body)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid signup or login input."}
    service.assert_not_called()


def test_invalid_json_does_not_echo_password(http):
    response = http.post("/login", content='{"password":"public-secret",', headers={"Content-Type": "application/json"})
    assert response.status_code == 422 and "public-secret" not in response.text


def test_projects_are_public_ids_only(http, monkeypatch):
    monkeypatch.setattr(accounts, "list_projects", Mock(return_value=["ALPHA", "BETA"]))
    assert http.get("/projects").json() == ["ALPHA", "BETA"]


def test_logout_requires_authentication_and_revokes_current_token(http, monkeypatch):
    revoke = Mock()
    monkeypatch.setattr(accounts, "logout", revoke)
    assert http.post("/logout").status_code == 401
    revoke.assert_not_called()
    api.app.dependency_overrides[api.get_current_user] = lambda: "demo"
    response = http.post("/logout", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 204 and response.content == b""
    revoke.assert_called_once_with("demo", TOKEN)
