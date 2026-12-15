from hashlib import sha256
import json
import subprocess
import sys
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from week5 import api, auth
from week5.jira import settings

TOKEN = "standalone-test-token-" + "A" * 32
BODY = {"project_id": "ALPHA", "question": "Find sprint 12 blockers"}


@pytest.fixture
def registry(tmp_path, monkeypatch):
    path = tmp_path / "tokens.json"
    monkeypatch.setattr(auth, "REGISTRY_PATH", path)
    path.write_text(json.dumps({"tokens": [{"token_sha256": sha256(TOKEN.encode()).hexdigest(),
                                           "user_id": "reader", "projects": ["ALPHA"]}]}))
    return path


def test_registry_authenticates_and_rechecks_revocation(registry):
    assert auth.verify_token(TOKEN) == "reader"
    auth.require_project_access("reader", "ALPHA")
    with pytest.raises(PermissionError):
        auth.require_project_access("reader", "BETA")
    registry.write_text('{"tokens": []}')
    with pytest.raises(PermissionError):
        auth.verify_token(TOKEN)
    with pytest.raises(PermissionError):
        auth.require_project_access("reader", "ALPHA")


def test_cli_creates_hashed_token_and_revokes_user(tmp_path, monkeypatch, capsys):
    path = tmp_path / "tokens.json"
    monkeypatch.setattr(auth, "REGISTRY_PATH", path)
    assert auth.main(["create", "--user", "reader", "--project", "ALPHA"]) == 0
    token = capsys.readouterr().out.strip()
    assert token not in path.read_text()
    assert auth.verify_token(token) == "reader"
    auth.main(["revoke", "--user", "reader"])
    with pytest.raises(PermissionError):
        auth.verify_token(token)


def test_actual_http_auth_denies_unknown_token_and_foreign_project(registry, monkeypatch):
    configured = Mock()
    monkeypatch.setattr(settings, "load_settings", configured)
    with TestClient(api.app) as http:
        assert http.post("/analyze-jira", json=BODY,
                         headers={"Authorization": "Bearer " + "B" * 43}).status_code == 401
        assert http.post("/analyze-jira", json={**BODY, "project_id": "BETA"},
                         headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 403
    configured.assert_not_called()


def test_bad_registry_fails_closed_without_exposing_contents(registry):
    registry.write_text("private malformed configuration")
    with TestClient(api.app) as http:
        response = http.post("/analyze-jira", json=BODY, headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 503
    assert "private" not in response.text


def test_week5_imports_and_offline_evaluation_work_when_other_weeks_are_blocked():
    code = '''
import importlib.abc
import sys
class BlockOtherWeeks(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"week3", "week4"}:
            raise ImportError("Other weeks are unavailable")
sys.meta_path.insert(0, BlockOtherWeeks())
from week5.api import app
from week5.evaluation.run import main
assert set(app.openapi()["paths"]) == {
    "/analyze-jira", "/analyze-jira/stream", "/analyze-jira/demo/{scenario}", "/jira-projects"}
assert main([]) == 0
'''
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
