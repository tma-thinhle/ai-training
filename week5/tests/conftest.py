from datetime import date
import json
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app.mock_jira import issue_summary
from week5.jira.client import JiraClient
from week5.jira.tools import RequestContext, ToolTrace

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def issues():
    return json.loads((ROOT / "data/jira/issues.json").read_text())


@pytest.fixture
def service(tmp_path, issues):
    requests = []

    def handle(request):
        requests.append(request)
        project = request.headers.get("X-Allowed-Project")
        if request.url.path.startswith("/issues/"):
            key = request.url.path.rsplit("/", 1)[1]
            found = next((i for i in issues if i["issue_key"] == key), None)
            if found is None:
                return httpx.Response(404)
            return httpx.Response(200 if found["project_id"] == project else 403, json=found)
        rows = [i for i in issues if i["project_id"] == project]
        if "/sprints/" in request.url.path:
            sprint = int(request.url.path.split("/")[-2])
            rows = [i for i in rows if i["sprint_id"] == sprint]
            return httpx.Response(200, json={"total": len(rows), "issues": [issue_summary(i) for i in rows[:25]]})
        return httpx.Response(200, json={"project_key": project, "issue_count": len(rows)})

    client = JiraClient(transport=httpx.MockTransport(handle), sleep=Mock())
    result = RequestContext(project_id="ALPHA", as_of=date(2026, 12, 8), jira_client=client,
        authorize=Mock(), trace=ToolTrace(tmp_path / "tools.jsonl"))
    result.requests = requests
    yield result
    client.close()
