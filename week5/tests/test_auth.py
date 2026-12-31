from hashlib import sha256
import json
import subprocess
import sys
import pytest

from week5 import auth

TOKEN = "standalone-test-token-" + "A" * 32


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


def test_bad_registry_fails_closed(registry):
    registry.write_text("private malformed configuration")
    with pytest.raises(ValueError):
        auth.verify_token(TOKEN)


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
assert set(app.openapi()["paths"]) == {"/analyze-jira", "/analyze-jira/stream", "/jira-projects", "/jira-export", "/jira-traces"}
assert main([]) == 0
'''
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
