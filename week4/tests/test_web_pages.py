"""Page/asset serving must not authenticate, connect to SQL or invoke a provider."""

from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from week4 import api
from week4.infra import database, provider


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setattr(database, "connect_database", Mock(side_effect=AssertionError("No SQL for HTML")))
    monkeypatch.setattr(provider, "load_settings", Mock(side_effect=AssertionError("No provider for HTML")))
    with TestClient(api.app) as client:
        yield client


@pytest.mark.parametrize("path,title", [("/login", "Login"), ("/signup", "Signup"), ("/ask", "Ask")])
def test_named_pages_serve_html_without_work_or_secrets(http, path, title):
    response = http.get(path)
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert f"{title} · Knowledge" in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "OPENAI_API_KEY" not in response.text and "DATABASE_URL" not in response.text
    assert f'method="post" action="{path}"' in response.text


def test_home_redirects_to_login(http):
    response = http.get("/", follow_redirects=False)
    assert response.status_code == 307 and response.headers["location"] == "/login"


@pytest.mark.parametrize("asset", ["css/app.css", "js/session.js", "js/auth.js", "js/ask.js", "favicon.svg"])
def test_only_public_assets_are_served(http, asset):
    response = http.get("/assets/" + asset)
    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/assets/routes.py", "/assets/pages/login.html", "/assets/.env",
                                  "/assets/%2e%2e/routes.py"])
def test_source_and_private_files_are_not_static_assets(http, path):
    assert http.get(path).status_code == 404
