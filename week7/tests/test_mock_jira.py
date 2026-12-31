from fastapi.testclient import TestClient

from week7.mock_jira import app


def test_read_only_jira_issues():
    with TestClient(app) as client:
        response = client.get("/projects/ALPHA/sprints/12/issues", headers={"X-Allowed-Project": "ALPHA"})
    assert response.status_code == 200 and len(response.json()) == 10


def test_cross_project_denied():
    with TestClient(app) as client:
        response = client.get("/projects/BETA/sprints/12/issues", headers={"X-Allowed-Project": "ALPHA"})
    assert response.status_code == 403


def test_no_write_endpoint():
    with TestClient(app) as client:
        response = client.post("/issues/ALPHA-101", json={"status": "Done"})
    assert response.status_code in (404, 405)
