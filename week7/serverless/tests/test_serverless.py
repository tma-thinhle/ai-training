"""Serverless behavior against DynamoDB Local and a typed native-search boundary."""

import os
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4
from unittest.mock import Mock

import boto3
import httpx
import pytest
from botocore.stub import Stubber
from fastapi.testclient import TestClient
from mangum import Mangum

from week7 import mock_jira
from week7.documents.agent import Query
from week7.release_check import check, login_headers
from week7.release_fixture import DOCUMENT, ISSUE, PROJECT, REQUESTER, REVIEWER, SPRINT, vector
from week7.reporting.models import Generate
from week7.serverless import accounts, dispatch
from week7.serverless.api import create_app
from week7.serverless.ddb import Table, encode
from week7.serverless.reports import ClaimBusy, Reports
from week7.serverless.retrieval import NativeVectors, search_batch
from week7.serverless.setup import LOCAL_PASSWORDS, initialize, seed_document
from week7.serverless.worker import run_one
from week7.settings import Settings


def client(endpoint=None):
    return boto3.client("dynamodb", region_name="us-east-1", endpoint_url=endpoint,
                        aws_access_key_id="local", aws_secret_access_key="local")


@pytest.fixture
def db():
    endpoint = os.environ.get("WEEK7_DDB_TEST_ENDPOINT")
    if not endpoint:
        pytest.skip("Set WEEK7_DDB_TEST_ENDPOINT to an isolated DynamoDB Local instance.")
    assert endpoint.startswith("http://")
    aws = client(endpoint)
    name = "week7-test-" + uuid4().hex
    aws.create_table(
        TableName=name, BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"} for key in ("pk", "sk")],
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
    )
    aws.get_waiter("table_exists").wait(TableName=name)
    table = Table(name, aws)
    try:
        initialize(table, LOCAL_PASSWORDS)
        yield table
    finally:
        aws.delete_table(TableName=name)


class IndexBoundary:
    """Supply only index-returned keys. DynamoDB Local has no SearchVectors implementation."""

    def __init__(self, table):
        self.table = table

    def keys(self, project, as_of, query_vector):
        assert len(query_vector) == 1536
        return [row for row in self.table.query(f"DOC#{project}#{DOCUMENT['doc_id']}", "CHUNK#")]


def test_native_search_uses_supported_aws_request_and_result_shape():
    aws = client()
    pk = {"pk": "DOC#ALPHA#sample", "sk": "CHUNK#example"}
    expected = {
        "TableName": "week7-test", "IndexName": "DocumentVectors", "TopK": 12,
        "SearchVector": [{"N": str(float(n))} for n in vector()],
        "SearchConditionExpression": "#project = :project AND #approved = :approved AND #date <= :date",
        "ExpressionAttributeNames": {"#project": "vector_project", "#approved": "vector_approved",
                                     "#date": "vector_effective"},
        "ExpressionAttributeValues": encode({":project": "ALPHA", ":approved": 1,
                                            ":date": date(2026, 1, 1).toordinal()}),
        "ProjectionExpression": "pk,sk",
    }
    effective = date(2026, 1, 1)
    with Stubber(aws) as stub:
        stub.add_response("search_vectors", {"SearchResults": [{"Item": encode(pk), "Score": 0.0}]}, expected)
        assert NativeVectors(Table("week7-test", aws)).keys("ALPHA", effective, vector()) == [pk]


def test_real_storage_full_release_http_workflow(db, monkeypatch):
    cfg = Settings("", accounts=True)
    monkeypatch.setattr(mock_jira, "PROJECTS", {*mock_jira.PROJECTS, PROJECT})
    monkeypatch.setattr(mock_jira, "ISSUES", [*mock_jira.ISSUES, ISSUE])

    def relay(request):
        with TestClient(mock_jira.app) as jira:
            reply = jira.get(request.url.path, headers=dict(request.headers))
        return httpx.Response(reply.status_code, content=reply.content, headers=reply.headers)

    with TestClient(create_app(db, cfg), base_url="https://week7.test") as web:
        original = web.request

        def request(method, path, **kwargs):
            response = original(method, path, **kwargs)
            if method == "POST" and path == "/api/reports" and response.status_code == 202:
                job = response.json()["job_id"]
                marker = db.query("QUEUE", "WAIT#", limit=1)[0]
                assert marker["job_id"] == job
                send = Mock()
                monkeypatch.setenv("WEEK7_REPORT_QUEUE", "reports")
                monkeypatch.setattr(dispatch.boto3, "client", lambda service: send)
                event = {"Records": [{"eventSource": "aws:dynamodb", "eventName": "INSERT",
                    "dynamodb": {"NewImage": encode(marker)}}]}
                send.send_message.side_effect = ConnectionError("SQS unavailable")
                with pytest.raises(ConnectionError):
                    dispatch.handler(event, None)
                assert db.get("JOB#" + job)["status"] == "queued"
                send.send_message.side_effect = None
                dispatch.handler(event, None)
                raw = send.send_message.call_args.kwargs
                assert raw["QueueUrl"] == "reports"
                message = dispatch.read_message({"body": raw["MessageBody"]})
                db.replace("DRILL#" + job, "META", {"ttl": 4_000_000_000})
                args = {"vectors": IndexBoundary(db), "transport": httpx.MockTransport(relay), "message": message}
                with pytest.raises(RuntimeError, match="Report generation interrupted"):
                    run_one(db, cfg, **args)
                first = db.get("JOB#" + job)
                assert first["status"] == "running" and first["attempt"] == 1
                with pytest.raises(ClaimBusy):
                    run_one(db, cfg, **args)
                db.replace(first["pk"], "META", {**first, "expires": 0}, first)
                assert run_one(db, cfg, **args) == job
                assert run_one(db, cfg, **args) is None
                assert db.query("QUEUE", "WAIT#") == []
                assert len(db.query("PROJECT#" + PROJECT, "REPORT#")) == 1
                saved = db.get("JOB#" + job)
                assert saved["attempt"] == 2
                failure = db.get("RUN#" + str(saved["run_id"])) or {}
                assert saved["status"] == "ready", (saved["error_code"], failure.get("failure_type"))
            return response

        monkeypatch.setattr(web, "request", request)
        job_id = check(web, LOCAL_PASSWORDS["requester"], LOCAL_PASSWORDS["reviewer"], wait_seconds=8)
        author = login_headers(web, REQUESTER, LOCAL_PASSWORDS["requester"])
        reviewer = login_headers(web, REVIEWER, LOCAL_PASSWORDS["reviewer"])
        assert web.get(f"/api/jobs/{job_id}/activity", headers=author).json()["events"]
        run_id = web.get(f"/api/jobs/{job_id}", headers=reviewer).json()["run_id"]
        trace = web.get(f"/api/runs/{run_id}", headers=author).json()
        assert any(step["name"] == "documents" and step["method"] == "multi-query" for step in trace["steps"])
        accounts.invite(db, "other-project", "test-other-project-password", "BETA", "pm")
        outsider = login_headers(web, "other-project", "test-other-project-password")
        assert web.get(f"/api/reports/{job_id}", headers=outsider).status_code == 404
        assert web.get(f"/api/runs/{run_id}", headers=outsider).status_code == 404


def test_claim_fencing_and_exact_queue_capacity(db):
    reports = Reports(db, limit=1, lease=0)
    payload = Generate(project_id=PROJECT, sprint_id=SPRINT)
    created = reports.enqueue(REQUESTER, payload, "first")
    with ThreadPoolExecutor(max_workers=3) as pool:
        result = list(pool.map(lambda _: reports.enqueue(REQUESTER, payload, "first"), range(3)))
    assert {item["job_id"] for item in result} == {created["job_id"]}
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        reports.enqueue(REQUESTER, payload, "second")
    assert error.value.status_code == 429
    first = reports.claim()
    second = reports.claim()
    assert first["job_id"] == second["job_id"] and second["attempt"] == 2
    assert not reports.finish(first, error="stale claim")
    assert reports.finish(second, error="current attempt", code="jira_timeout")
    assert reports.retry(REQUESTER, created["job_id"])["status"] == "queued"


def test_deadletter_only_finalizes_the_matching_delivery(db, monkeypatch):
    reports = Reports(db, limit=2, lease=0)
    payload = Generate(project_id=PROJECT, sprint_id=SPRINT)
    job_id = reports.enqueue(REQUESTER, payload, "deadletter")["job_id"]
    first_marker = db.get("JOB#" + job_id)["marker"]
    first = reports.claim(job_id, first_marker)
    assert reports.finish(first, error="temporary issue", code="jira_timeout")
    reports.retry(REQUESTER, job_id)
    second_marker = db.get("JOB#" + job_id)["marker"]
    assert reports.claim(job_id, first_marker) is None
    monkeypatch.setattr(dispatch, "database", lambda: db)

    def send(marker):
        dispatch.handler({"Records": [{"eventSource": "aws:sqs", "body": json.dumps({
            "job_id": job_id, "delivery": marker,
        })}]}, None)

    send(first_marker)
    assert db.get("JOB#" + job_id)["status"] == "queued"
    assert db.get("QUEUE", "COUNT")["count"] == 1
    assert reports.claim(job_id, second_marker)["status"] == "running"
    send(second_marker)
    send(second_marker)
    job = db.get("JOB#" + job_id)
    assert (job["status"], job["error_code"]) == ("failed", "worker_retry_limit")
    assert db.get("QUEUE", "COUNT")["count"] == 0
    assert db.get("REPORT#" + job_id) is None


def test_refresh_token_replay_revokes_the_whole_session(db):
    cfg = Settings("", accounts=True)
    with TestClient(create_app(db, cfg), base_url="https://week7.test") as web:
        login = web.post("/api/auth/login", json={"username": REQUESTER, "password": LOCAL_PASSWORDS["requester"]})
        original = web.cookies.get("__Host-week7-refresh")
        assert login.status_code == 200 and "httponly" in login.headers["set-cookie"].lower()
        refreshed = web.post("/api/auth/refresh", json={})
        assert refreshed.status_code == 200
        auth = {"Authorization": "Bearer " + refreshed.json()["access_token"]}
        assert web.get("/api/me", headers=auth).status_code == 200
        assert web.post("/api/auth/refresh", json={}, headers={"Cookie": "__Host-week7-refresh=" + original}).status_code == 401
        assert web.get("/api/me", headers=auth).status_code == 401


def test_search_rechecks_document_scope_and_revoked_approval(db):
    from datetime import date
    seed_document(db, {**DOCUMENT, "project_id": "ALPHA"}, lambda texts: [vector() for _ in texts])
    allowed = db.query("DOC#" + PROJECT + "#" + DOCUMENT["doc_id"], "CHUNK#")[0]
    foreign = db.query("DOC#ALPHA#" + DOCUMENT["doc_id"], "CHUNK#")[0]
    request = Generate(project_id=PROJECT, sprint_id=SPRINT, as_of=date.today())

    class StaleIndex:
        def keys(self, project, as_of, vector):
            return [foreign, allowed]

    class Provider:
        def embed(self, queries, **options):
            return [vector() for _ in queries]

    queries = [Query(issue_keys=[], query="release handoff")]
    assert len(search_batch(db, StaleIndex(), REQUESTER, request, queries, Provider())[0]) == 1
    doc = db.get(allowed["pk"])
    db.replace(doc["pk"], doc["sk"], {**doc, "approved": False}, doc)
    assert search_batch(db, StaleIndex(), REQUESTER, request, queries, Provider()) == [{}]


def test_lambda_adapter_serves_ui_and_secure_login_cookie(db):
    adapter = Mangum(create_app(db, Settings("", accounts=True)), lifespan="off")

    def call(method, path, body=None):
        return adapter({
            "version": "2.0", "routeKey": "$default", "rawPath": path, "rawQueryString": "",
            "headers": {"host": "stage.example", "content-type": "application/json"},
            "body": json.dumps(body) if body is not None else "",
            "requestContext": {"stage": "$default", "http": {"method": method, "path": path,
                                "sourceIp": "127.0.0.1", "protocol": "HTTP/1.1"}},
            "isBase64Encoded": False,
        }, None)

    assert call("GET", "/")["statusCode"] == 200
    login = call("POST", "/api/auth/login", {"username": REQUESTER, "password": LOCAL_PASSWORDS["requester"]})
    assert login["statusCode"] == 200
    assert any(value.startswith("__Host-week7-refresh=") and "Secure" in value for value in login["cookies"])


def test_roll_forward_reads_existing_approval_and_preserves_waiting_job(db):
    reports = Reports(db)
    stamp = "2026-01-01T00:00:00+00:00"
    rid, run_id = str(uuid4()), str(uuid4())
    pk = "REPORT#" + rid
    queued = reports.enqueue(REQUESTER, Generate(project_id=PROJECT, sprint_id=SPRINT), "waiting")
    payload = {
        "id": rid, "run_id": run_id, "project_id": PROJECT, "creator": REQUESTER, "sprint_id": SPRINT,
        "as_of": "2026-01-01", "mode": "live", "revision": 1, "state": "approved", "title": "Prior report",
        "complete": True, "created": stamp, "updated": stamp, "warnings": [], "format_version": 1,
        "approved": {"revision": 1, "actor": REVIEWER, "event_id": 1}, "event_order": 1,
    }
    db.replace(pk, "META", payload)
    db.replace(pk, "VERSION#0000000001", {"sections": {name: [] for name in (
        "progress", "done", "blockers", "risks", "actions", "gaps")}})
    db.replace(pk, "EVIDENCE", {"evidence": {}})
    db.replace(pk, "EVENT#0000000001", {"revision": 1, "actor": REVIEWER, "action": "approve",
                                       "event_id": 1, "event_order": 1})
    from week7.reporting.models import Action
    sent = reports.change(REVIEWER, rid, "send", Action(expected_revision=1))
    assert sent["receipt"]["approval"] == 1
    assert db.get(pk)["format_version"] == 2
    assert reports.claim()["job_id"] == queued["job_id"]


@pytest.mark.parametrize("compatible", [True, False])
def test_deploy_failure_only_reverts_compatible_images(monkeypatch, compatible):
    from week7.serverless import cloud
    from week7.serverless.reports import DATA_FORMAT

    config = {"account": "123456789012", "region": "us-east-1", "repository": "stage",
              "stage": "week7-demo-test", "url": "https://test.example"}
    prefix = "123456789012.dkr.ecr.us-east-1.amazonaws.com/stage@sha256:"
    previous, candidate = prefix + "1" * 64, prefix + "2" * 64
    lambdas = Mock()
    lambdas.get_function.return_value = {"Code": {"ResolvedImageUri": previous}}
    monkeypatch.setattr(cloud.httpx, "get", lambda *args, **kwargs: httpx.Response(
        200, json={"data_format": DATA_FORMAT if compatible else DATA_FORMAT - 1, "release": "a" * 40},
    ))
    update = Mock()
    verification = Mock(side_effect=[ValueError("Failure injected"), None])
    monkeypatch.setattr(cloud, "update", update)
    monkeypatch.setattr(cloud, "seed", Mock())
    monkeypatch.setattr(cloud, "verify", verification)
    with pytest.raises(ValueError, match="restored and verified" if compatible else "Inspect persisted data"):
        cloud.deploy(lambdas, config, candidate, "b" * 40)
    assert [call.args[-1] for call in update.call_args_list] == (
        [candidate] * len(cloud.NAMES) + ([previous] * len(cloud.NAMES) if compatible else [])
    )
    assert verification.call_count == (2 if compatible else 1)
