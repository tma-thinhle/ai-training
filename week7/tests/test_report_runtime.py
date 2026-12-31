from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from week7.api import create_app
from week7.auth import set_password
from week7.db import connect, init
from week7.reporting import jobs
from week7.reporting import activity
from week7.settings import settings
from week7.tests.support import fake_provider, fixture_search, prepare, relay, session
from week7.worker import run_next
from week7.model_budget import BudgetBlocked, ModelBudget
from week7.release_check import check, login_headers
from week7.release_fixture import ISSUE, PROJECT, REQUESTER, REVIEWER, seed_release_project


REPORT_REQUEST = {"project_id": "ALPHA", "sprint_id": 12}
WORKFLOW = {
    "transport": httpx.MockTransport(relay),
    "provider_factory": fake_provider,
    "search": fixture_search,
}
TEST_PASSWORD = "synthetic-test-account-password"


@pytest.fixture
def database():
    try:
        cfg = settings(test=True)
    except ValueError as error:
        pytest.skip(str(error))
    with connect(cfg) as db:
        init(db)
    prepare(cfg)
    return cfg


def test_worker_recovers_same_report_and_rejects_stale_attempt(database):
    client = session(database, "alpha-member")
    submitted = client.post("/api/reports", json=REPORT_REQUEST).json()
    job_id = submitted["job_id"]
    with connect(database) as db:
        first = jobs.claim(db, job_id)
        assert first["attempt"] == 1
        assert jobs.claim(db, job_id) is None
        db.execute("UPDATE report_jobs SET started=now()-interval '3 minutes' WHERE job_id=%s", (job_id,))
    assert run_next(database, job_id=job_id, **WORKFLOW)
    job = client.get(submitted_path := f"/api/jobs/{job_id}").json()
    assert job["status"] == "ready" and job["report_id"] == job_id
    with connect(database) as db:
        assert not jobs.finish(db, job_id, first["attempt"], error="Old attempt")
        with pytest.raises(HTTPException, match="claim_lost"):
            jobs.require_claim(db, job_id, first["attempt"])
    assert client.get(submitted_path).json()["status"] == "ready"
    events = client.get(submitted_path + "/activity").json()["events"]
    assert any(event["outcome"] == "retry" and event["details"]["attempt"] == 2 for event in events)


def test_interrupted_job_stops_at_attempt_limit(database):
    client = session(database, "alpha-member")
    job_id = client.post("/api/reports", json=REPORT_REQUEST).json()["job_id"]
    with connect(database) as db:
        jobs.claim(db, job_id)
        db.execute("UPDATE report_jobs SET started=now()-interval '3 minutes' WHERE job_id=%s", (job_id,))
    limited = replace(database, job_max_attempts=1)
    assert not run_next(limited, job_id=job_id, **WORKFLOW)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "failed" and job["error"] == "Worker retry limit reached."


def test_overlap_commits_one_report_and_telemetry_failure_does_not_block_work(database, monkeypatch):
    client = session(database, "alpha-member")
    job_id = client.post("/api/reports", json=REPORT_REQUEST).json()["job_id"]

    def overlap(*args):
        def compose(evidence):
            with connect(database) as db:
                db.execute("UPDATE report_jobs SET started=now()-interval '3 minutes' WHERE job_id=%s", (job_id,))
            assert run_next(database, job_id=job_id, **WORKFLOW)
            return fake_provider().compose(evidence)

        provider = fake_provider(*args)
        provider.compose = compose
        return provider

    def lost_event(db, *args):
        db.execute("SELECT 1 FROM deliberately_missing_telemetry_table")

    monkeypatch.setattr(activity, "record", lost_event)
    assert run_next(database, job_id=job_id, **{**WORKFLOW, "provider_factory": overlap})
    current = client.get(f"/api/jobs/{job_id}").json()
    assert current["status"] == "ready" and current["telemetry_gap"]
    with connect(database) as db:
        assert db.execute("SELECT count(*) AS count FROM reports WHERE id=%s", (job_id,)).fetchone()["count"] == 1


def test_accounts_scope_queue_and_require_peer_approval_for_each_revision(database, monkeypatch):
    cfg = replace(database, accounts=True)
    monkeypatch.setenv("WEEK7_RELEASE", "local-test-build")
    author, reviewer, outsider = [f"week7-test-{uuid4()}" for _ in range(3)]
    with connect(cfg) as db:
        for actor, project in ((author, "ALPHA"), (reviewer, "ALPHA"), (outsider, "BETA")):
            db.execute("INSERT INTO users(actor) VALUES(%s)", (actor,))
            db.execute("INSERT INTO memberships VALUES(%s,%s,'pm')", (actor, project))
            set_password(db, actor, TEST_PASSWORD)

    with TestClient(create_app(cfg)) as client:
        assert client.get("/readyz").json() == {"status": "ready", "release": "local-test-build"}
        assert client.get("/").status_code == 200
        assert "Authorize" not in client.get("/").text
        credentials = {actor: login_headers(client, actor, TEST_PASSWORD) for actor in (author, reviewer, outsider)}
        assert client.get("/api/me", headers={"X-Demo-User": "alpha-pm"}).status_code == 401
        me = client.get("/api/me", headers=credentials[author]).json()
        assert me == {"actor": author, "projects": [{"project_id": "ALPHA", "role": "pm"}]}
        assert client.post("/api/reports", headers=credentials[author], data=REPORT_REQUEST).status_code == 415
        assert client.post(
            "/api/reports", headers=credentials[author], json={**REPORT_REQUEST, "demo_scenario": "jira-retry"},
        ).status_code == 422
        submitted = client.post("/api/reports", headers=credentials[author], json=REPORT_REQUEST)
        assert submitted.status_code == 202, submitted.text
        job_id = submitted.json()["job_id"]
        assert client.get(f"/api/jobs/{job_id}", headers=credentials[outsider]).status_code == 404
        queue = client.get("/api/jobs", headers=credentials[outsider]).json()
        assert all(row["project_id"] == "BETA" for row in queue["jobs"])
        assert run_next(cfg, job_id=job_id, **WORKFLOW)
        path = f"/api/reports/{job_id}"
        revision = {"expected_revision": 1}
        assert client.post(path + "/submit", headers=credentials[author], json=revision).status_code == 200
        assert client.post(path + "/approve", headers=credentials[author], json=revision).status_code == 403
        assert client.post(path + "/approve", headers=credentials[outsider], json=revision).status_code == 404
        approved = client.post(path + "/approve", headers=credentials[reviewer], json=revision)
        assert approved.status_code == 200
        approved = approved.json()
        edited = client.patch(path, headers=credentials[author], json={
            **revision, "expected_state": "approved", "title": "Revised report", "sections": approved["sections"],
        })
        assert edited.status_code == 200, edited.text
        assert edited.json()["revision"] == 2 and edited.json()["state"] == "draft"
        revision = {"expected_revision": 2}
        assert client.post(path + "/send", headers=credentials[reviewer], json=revision).status_code == 409
        assert client.post(path + "/submit", headers=credentials[author], json=revision).status_code == 200
        assert client.post(path + "/approve", headers=credentials[reviewer], json=revision).status_code == 200
        sent = client.post(path + "/send", headers=credentials[reviewer], json=revision)
        assert sent.status_code == 200 and sent.json()["receipt"]["revision"] == 2


def test_capacity_blocks_new_work_but_allows_idempotent_resubmission(database):
    with connect(database) as db:
        waiting = db.execute("SELECT count(*) AS count FROM report_jobs WHERE status='queued'").fetchone()["count"]
    client = session(replace(database, max_queued=waiting + 1), "alpha-member")
    request_key = {"Idempotency-Key": str(uuid4())}
    created = client.post("/api/reports", json=REPORT_REQUEST, headers=request_key)
    assert created.status_code == 202
    refused = client.post("/api/reports", json=REPORT_REQUEST)
    assert refused.status_code == 429 and refused.headers["Retry-After"]
    repeat = client.post("/api/reports", json=REPORT_REQUEST, headers=request_key)
    assert repeat.status_code == 202 and repeat.json()["job_id"] == created.json()["job_id"]


def test_retry_preserves_report_id_and_requires_the_requester(database):
    cfg = replace(database, accounts=True)
    author, other = [f"week7-test-{uuid4()}" for _ in range(2)]
    with connect(cfg) as db:
        for actor in (author, other):
            db.execute("INSERT INTO users(actor) VALUES(%s)", (actor,))
            db.execute("INSERT INTO memberships VALUES(%s,'ALPHA','member')", (actor,))
            set_password(db, actor, TEST_PASSWORD)
    with TestClient(create_app(cfg)) as client:
        auth = login_headers(client, author, TEST_PASSWORD)
        other_headers = login_headers(client, other, TEST_PASSWORD)
        job_id = client.post("/api/reports", headers=auth, json=REPORT_REQUEST).json()["job_id"]
        with connect(cfg) as db:
            jobs.claim(db, job_id)
            jobs.finish(db, job_id, 1, error="Jira timed out.", error_code="jira_timeout")
        path = f"/api/jobs/{job_id}"
        assert client.get(path, headers=auth).json()["retryable"]
        assert client.post(path + "/retry", headers=other_headers, json={}).status_code == 409
        for _ in range(2):
            restarted = client.post(path + "/retry", headers=auth, json={})
            assert restarted.status_code == 202 and restarted.json()["job_id"] == job_id
        assert run_next(cfg, job_id=job_id, **WORKFLOW)
        assert client.get(path, headers=auth).json()["report_id"] == job_id


def test_model_budget_reserves_capacity_before_concurrent_requests(database):
    with connect(database) as db:
        used = db.execute(
            """SELECT COALESCE(sum(cost_microusd) FILTER (WHERE category='reviewer'),0) AS reviewer,
            COALESCE(sum(cost_microusd) FILTER (WHERE category='evaluation'),0) AS evaluation
            FROM model_reservations WHERE day=CURRENT_DATE""",
        ).fetchone()
    cfg = replace(
        database, daily_microusd=used["reviewer"] + used["evaluation"] + 150,
        evaluation_microusd=used["evaluation"] + 50,
        input_price=1_000_000, output_price=1_000_000, embedding_price=1_000_000,
    )
    budget = ModelBudget(cfg)

    def reserve():
        try:
            return budget.reserve(60, 0, cfg.embedding_price, 0)[0]
        except BudgetBlocked:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(lambda _: reserve(), range(2)))
    assert attempts.count(None) == 1
    budget.settle(next(item for item in attempts if item), 20, 0, cfg.embedding_price, 0)
    assert reserve() is not None
    assert reserve() is None
    evaluation = ModelBudget(replace(cfg, spend_category="evaluation"))
    assert evaluation.reserve(50, 0, cfg.embedding_price, 0)[0]
    with pytest.raises(BudgetBlocked, match="evaluation"):
        evaluation.reserve(1, 0, cfg.embedding_price, 0)


def test_model_allowance_is_shared_between_attempts(database):
    client = session(database, "alpha-member")
    job_id = client.post("/api/reports", json=REPORT_REQUEST).json()["job_id"]
    cfg = replace(database, model_job=job_id, requests=2, inputs=500, outputs=200,
                  daily_microusd=1_000_000, evaluation_microusd=0,
                  input_price=1_000_000, output_price=1_000_000, embedding_price=1_000_000)
    first = ModelBudget(cfg)
    first.reserve(100, 160, cfg.input_price, cfg.output_price)
    replacement = ModelBudget(cfg)
    _, remaining = replacement.reserve(100, 200, cfg.input_price, cfg.output_price)
    assert remaining == 40
    with pytest.raises(BudgetBlocked, match="request"):
        replacement.reserve(100, 0, cfg.embedding_price, 0)


def test_release_check_admits_only_its_accounts_and_uses_pgvector(database, monkeypatch):
    from week7 import mock_jira

    cfg = replace(database, accounts=True)
    passwords = {REQUESTER: TEST_PASSWORD, REVIEWER: TEST_PASSWORD + "-reviewer"}
    with connect(cfg) as db:
        seed_release_project(db)
        for actor, role in ((REQUESTER, "member"), (REVIEWER, "pm")):
            db.execute("INSERT INTO users(actor) VALUES(%s) ON CONFLICT DO NOTHING", (actor,))
            db.execute("INSERT INTO memberships VALUES(%s,%s,%s) ON CONFLICT DO NOTHING", (actor, PROJECT, role))
            set_password(db, actor, passwords[actor])
    monkeypatch.setattr(mock_jira, "PROJECTS", {*mock_jira.PROJECTS, PROJECT})
    monkeypatch.setattr(mock_jira, "ISSUES", [*mock_jira.ISSUES, ISSUE])
    with TestClient(create_app(cfg)) as client:
        create_request = client.request

        def request(method, path, **kwargs):
            response = create_request(method, path, **kwargs)
            if method == "POST" and path == "/api/reports" and response.status_code == 202:
                assert run_next(cfg, job_id=response.json()["job_id"], transport=httpx.MockTransport(relay))
            return response

        monkeypatch.setattr(client, "request", request)
        job_id = check(client, passwords[REQUESTER], passwords[REVIEWER], wait_seconds=8)
        headers = login_headers(client, REQUESTER, passwords[REQUESTER])
        run = client.get(f"/api/jobs/{job_id}", headers=headers).json()["run_id"]
        trace = client.get(f"/api/runs/{run}", headers=headers).json()
        assert any(step["name"] == "documents" and step["method"] == "multi-query" for step in trace["steps"])


def test_bearer_refresh_rotation_replay_and_logout(database):
    cfg = replace(database, accounts=True)
    actor = f"week7-auth-{uuid4()}"
    with connect(cfg) as db:
        db.execute("INSERT INTO users(actor) VALUES(%s)", (actor,))
        set_password(db, actor, TEST_PASSWORD)

    with TestClient(create_app(cfg), base_url="https://reports.example.test") as client:
        assert client.get("/api/me", auth=(actor, TEST_PASSWORD)).status_code == 401
        login = client.post("/api/auth/login", json={"username": actor, "password": TEST_PASSWORD})
        assert login.status_code == 200
        original = client.cookies.get("__Host-week7-refresh")
        cookie = login.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
        assert "refresh_token" not in login.json()
        access = {"Authorization": "Bearer " + login.json()["access_token"]}
        assert client.get("/api/me", headers=access).status_code == 200
        assert client.post("/api/auth/refresh", json={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        with connect(cfg) as db:
            db.execute("UPDATE auth_tokens SET expires_at=now()-interval '1 second' WHERE kind='access' AND session_id IN (SELECT id FROM auth_sessions WHERE actor=%s)", (actor,))
        assert client.get("/api/me", headers=access).status_code == 401
        renewed = client.post("/api/auth/refresh", json={})
        assert renewed.status_code == 200 and client.cookies.get("__Host-week7-refresh") != original
        active = {"Authorization": "Bearer " + renewed.json()["access_token"]}
        assert client.get("/api/me", headers=active).status_code == 200
        replay = client.post("/api/auth/refresh", json={}, headers={"Cookie": "__Host-week7-refresh=" + original})
        assert replay.status_code == 401
        assert client.get("/api/me", headers=active).status_code == 401
        assert client.post("/api/auth/refresh", json={}).status_code == 401

        new_access = login_headers(client, actor, TEST_PASSWORD)
        assert client.post("/api/auth/logout", headers=new_access, json={}).status_code == 204
        assert client.get("/api/me", headers=new_access).status_code == 401
        new_access = login_headers(client, actor, TEST_PASSWORD)
        with connect(cfg) as db:
            set_password(db, actor, TEST_PASSWORD + "-changed")
        assert client.get("/api/me", headers=new_access).status_code == 401


def test_login_attempts_are_bounded(database):
    config = replace(database, accounts=True)
    username = f"absent-{uuid4()}"
    with TestClient(create_app(config)) as client:
        payload = {"username": username, "password": "wrong-password"}
        for _ in range(8):
            assert client.post("/api/auth/login", json=payload).status_code == 401
        throttled = client.post("/api/auth/login", json=payload)
        assert throttled.status_code == 429 and throttled.headers["Retry-After"] == "600"
