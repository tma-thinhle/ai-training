"""Process report deliveries from SQS or the local test queue."""

import json
import logging
import os
from dataclasses import replace
from time import monotonic

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException

from week7.provider import Provider
from week7.release_fixture import PROJECT, REQUESTER, release_provider
from week7.reporting.models import Generate
from week7.reporting.workflow import generate_report
from week7.settings import settings

from .accounts import authorize
from .budget import DynamoBudget
from .ddb import database
from .reports import Reports
from .retrieval import NativeVectors, search_batch

logger = logging.getLogger(__name__)


class Run:
    def __init__(self, reports, job, *, interrupt=False):
        self.reports, self.job = reports, job
        self.run_id = self.failed_run = None
        self.interrupt = interrupt

    def authorize(self, actor, project):
        authorize(self.reports.db, actor, project)

    def emit(self, stage, outcome, **details):
        self.reports.activity(self.job["job_id"], stage, outcome, str(self.run_id) if self.run_id else None, **details)
        if self.interrupt and (stage, outcome) == ("documents", "running"):
            logger.error("Drill interrupted job=%s attempt=1", self.job["job_id"])
            raise RuntimeError("Simulated worker interruption after Jira retrieval")

    def complete(self, run, sections, evidence):
        if not self.reports.finish(self.job, run=run, sections=sections, evidence=evidence):
            raise HTTPException(409, {"code": "claim_lost"})


def jira_transport(function):
    client = boto3.client("lambda", config=Config(connect_timeout=2, read_timeout=8, retries={"total_max_attempts": 1}))

    def invoke(request):
        path = request.url.path
        event = {
            "version": "2.0", "routeKey": "$default", "rawPath": path, "rawQueryString": "",
            "headers": {"host": request.url.host, "x-allowed-project": request.headers["X-Allowed-Project"]},
            "requestContext": {"stage": "$default", "http": {"method": "GET", "path": path,
                "sourceIp": "127.0.0.1", "protocol": "HTTP/1.1"}},
            "isBase64Encoded": False,
        }
        try:
            reply = client.invoke(FunctionName=function, Payload=json.dumps(event).encode())
        except (BotoCoreError, ClientError):
            return httpx.Response(503)
        response = json.load(reply["Payload"])
        if "FunctionError" in reply:
            return httpx.Response(503)
        return httpx.Response(response["statusCode"], text=response.get("body", ""), headers=response.get("headers", {}))

    return httpx.MockTransport(invoke)


def run_one(db, cfg, *, vectors=None, transport=None, message=None):
    reports = Reports(db, limit=cfg.max_queued or 25, attempts=cfg.job_max_attempts, lease=cfg.job_lease_seconds)
    job = reports.claim(message["job_id"], message["delivery"]) if message else reports.claim()
    if not job:
        return None
    fixture = job["project_id"] == PROJECT and job["requested_by"] == REQUESTER
    interrupt = bool(message and fixture and job["attempt"] == 1 and db.get("DRILL#" + job["job_id"]))
    run = Run(reports, job, interrupt=interrupt)
    index = vectors or NativeVectors(db)

    def provider(config, deadline):
        budget = DynamoBudget(db, config)
        return Provider(config, deadline, budget_factory=lambda _: budget)

    def search(_cfg, actor, request, queries, model):
        return search_batch(db, index, actor, request, queries, model)

    try:
        request = Generate(project_id=job["project_id"], sprint_id=job["sprint_id"], as_of=job["as_of"])
        generate_report(
            replace(cfg, accounts=True, model_job=job["job_id"]), job["requested_by"], request, transport=transport,
            search_batch=search, report_id=job["job_id"],
            provider_factory=release_provider if fixture else provider, activity=run, persistence=run,
        )
    except HTTPException as error:
        details = error.detail if isinstance(error.detail, dict) else {}
        code = details.get("code", "access_denied" if error.status_code in (403, 404) else "generation_failed")
        if code == "claim_lost":
            if message:
                raise
        elif message and error.status_code >= 500 and code not in {"model_budget_blocked", "model_credentials_rejected"}:
            logger.warning("Retrying job=%s attempt=%s code=%s", job["job_id"], job["attempt"], code)
            raise RuntimeError("Report generation interrupted") from None
        elif not reports.finish(job, run=run.failed_run, error=details.get("message", "Report generation failed."), code=code) and message:
            raise RuntimeError("Unable to publish terminal job state")
    except Exception as error:
        logger.error("Job %s failed (%s)", job["job_id"], type(error).__name__)
        if message:
            raise RuntimeError("Report generation interrupted") from None
        reports.finish(job, error="Report generation failed.", code="generation_failed")
    return job["job_id"]


def handler(event, context):
    from .dispatch import read_message

    logging.getLogger().setLevel(logging.INFO)
    name = os.environ.get("WEEK7_JIRA_FUNCTION")
    cfg = settings()
    if cfg.enabled and (secret_arn := os.environ.get("WEEK7_OPENAI_SECRET")):
        from .setup import secret

        cfg = replace(cfg, key=secret(secret_arn))
    db = database()
    transport = jira_transport(name) if name else None
    for record in event["Records"]:
        run_one(db, cfg, transport=transport, message=read_message(record))


def main():
    logging.basicConfig(level=logging.INFO)
    cfg = settings()
    db = database()
    while True:
        if not run_one(db, cfg):
            import time
            time.sleep(1)


if __name__ == "__main__":
    main()
