from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from week7.mock_jira import app as jira_app

from ..api import create_app
from ..db import connect
from ..documents.search import FIELDS, SCOPE
from ..reporting.models import Item, Narrative
from ..settings import ROOT
from ..setup import seed
from ..worker import run_next


def relay(request):
    with TestClient(jira_app) as mock:
        result = mock.get(request.url.path, headers=dict(request.headers))
    return httpx.Response(result.status_code, headers=dict(result.headers), content=result.content)


def timeout(request):
    raise httpx.ReadTimeout("Injected")


def query_timeout(cfg, *args):
    with connect(cfg) as db:
        db.execute("SET LOCAL statement_timeout=5")
        db.execute("SELECT pg_sleep(0.1)")


def fixture_search(cfg, actor, request, issues, provider):
    with connect(cfg) as db:
        row = db.execute(
            f"SELECT {FIELDS} {SCOPE} ORDER BY doc_id,position LIMIT 1",
            (actor, request.project_id, request.as_of),
        ).fetchone()
    return {"doc:" + row["chunk_id"]: {**row, "effective": str(row["effective"])}} if row else {}


def fake_provider(*args):
    def compose(evidence):
        ref = next((ref for ref in evidence if ref.startswith("jira:")), None)
        return Narrative(
            risks=[],
            actions=[Item(text="Confirm readiness.", kind="proposal", refs=[ref])] if ref else [],
        )

    return SimpleNamespace(usage={}, compose=compose)


def prepare(cfg):
    with connect(cfg) as db:
        if db.info.dbname != "week7_test":
            raise ValueError("Dedicated test database required")
        db.execute((ROOT / "schema.sql").read_text())
        seed(db)


def session(cfg, actor="alpha-pm"):
    client = TestClient(create_app(cfg))
    client.headers["X-Demo-User"] = actor
    return client


def complete_job(client, cfg, body, **options):
    options.setdefault("transport", httpx.MockTransport(relay))
    options.setdefault("provider_factory", fake_provider)
    options.setdefault("search", fixture_search)
    response = client.post("/api/reports", json=body)
    assert response.status_code == 202, response.json()
    assert run_next(cfg, job_id=response.json()["job_id"], **options)
    return client.get(response.headers["Location"]).json()


def completed_report(client, cfg, body, **options):
    job = complete_job(client, cfg, body, **options)
    assert job["status"] == "ready", job
    response = client.get("/api/reports/" + job["report_id"])
    assert response.status_code == 200, response.json()
    return response.json()
