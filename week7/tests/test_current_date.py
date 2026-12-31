from contextlib import nullcontext
from datetime import date, datetime, UTC
from uuid import uuid4

from fastapi.testclient import TestClient

from week7.api import create_app
from week7.reporting.models import Generate


def test_default_as_of_uses_current_date():
    assert Generate(project_id="ALPHA", sprint_id=12).as_of == date.today()


def test_today_is_not_cached():
    with TestClient(create_app(config=object())) as client:
        response = client.get("/api/today")
    assert response.json() == {"as_of": date.today().isoformat()}
    assert response.headers["cache-control"] == "no-store"


def test_generate_overrides_old_input_date(monkeypatch):
    app = create_app(config=object())
    route = next(r for r in app.routes if r.path == "/api/reports" and "POST" in r.methods)
    app.dependency_overrides[route.dependant.dependencies[0].call] = lambda: "alpha-pm"
    captured = []

    def capture(db, actor, payload, request_key):
        captured.append(payload.as_of)
        return dict(
            job_id=uuid4(), requested_by=actor, project_id=payload.project_id,
            sprint_id=payload.sprint_id, status="queued", created=datetime.now(UTC),
            submitted_to=None, as_of=payload.as_of, report_id=None, run_id=None, error=None,
        )

    monkeypatch.setattr("week7.api.connect", lambda cfg: nullcontext())
    monkeypatch.setattr("week7.api.jobs.enqueue", capture)
    with TestClient(app) as client:
        response = client.post("/api/reports", json={"project_id": "ALPHA", "sprint_id": 12, "as_of": "2026-12-15"})
    assert response.status_code == 202
    assert captured == [date.today()]
