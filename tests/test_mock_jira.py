from fastapi.testclient import TestClient
from app.mock_jira import app
client=TestClient(app)
def test_read_only_jira_issues():
    r=client.get('/projects/ALPHA/sprints/12/issues',headers={'X-Allowed-Project':'ALPHA'})
    assert r.status_code==200 and len(r.json()["issues"])==r.json()["total"]==10

def test_cross_project_denied():
    r=client.get('/projects/BETA/sprints/12/issues',headers={'X-Allowed-Project':'ALPHA'})
    assert r.status_code==403

def test_no_write_endpoint():
    r=client.post('/issues/ALPHA-101',json={'status':'Done'},headers={'X-Allowed-Project':'ALPHA'})
    assert r.status_code==405 or r.status_code==404


def test_workflow_dataset_is_isolated_and_read_only():
    headers = {"X-Allowed-Project": "ALPHA", "X-Jira-Dataset": "workflow"}
    sprint = client.get("/projects/ALPHA/sprints/12/issues", headers=headers)
    assert sprint.headers["X-Jira-Dataset"] == "workflow"
    assert {issue["issue_key"] for issue in sprint.json()["issues"]} == {f"ALPHA-{key}" for key in range(1201, 1209)}
    assert client.get("/projects/ALPHA", headers=headers).json()["issue_count"] == 11
    assert client.get("/issues/ALPHA-1080", headers=headers).json()["assignee"] == "Maya"
    assert client.get("/issues/ALPHA-101", headers=headers).status_code == 404
    assert client.get("/issues/ALPHA-1080", headers={"X-Allowed-Project": "ALPHA"}).status_code == 404
    assert client.get("/issues/BETA-2190", headers=headers).status_code == 403
    assert client.get("/issues/ALPHA-1080", headers={**headers, "X-Jira-Dataset": "../issues.json"}).status_code == 422
    assert client.post("/issues/ALPHA-1080", headers=headers, json={"status": "Done"}).status_code == 405
