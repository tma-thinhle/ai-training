from datetime import date

from fastapi.testclient import TestClient

from week6.api import create_app
from week6.reporting.models import Generate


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

    def capture(cfg, actor, payload, **workflow):
        captured.append(payload.as_of)
        raise RuntimeError("stop before generation")

    monkeypatch.setattr("week6.api.generate_report", capture)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.post("/api/reports", json={"project_id": "ALPHA", "sprint_id": 12, "as_of": "2026-12-15"})
    assert captured == [date.today()]
