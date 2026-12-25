"""Run queued Week 7 reports in a separate process."""

import logging
import os
import signal
import sys
from dataclasses import replace
from threading import Event

import psycopg
from fastapi import HTTPException

from .db import connect
from .provider import validate_live_config
from .reporting import demo, jobs
from .reporting.activity import Activity
from .reporting.models import Generate
from .reporting.workflow import generate_report
from .settings import settings
from week7.release_fixture import PROJECT, REQUESTER, release_provider

logger = logging.getLogger(__name__)


def run_next(cfg, *, job_id=None, **workflow):
    with connect(cfg) as db:
        job = jobs.claim(db, job_id, lease_seconds=cfg.job_lease_seconds, max_attempts=cfg.job_max_attempts)
        if job is None:
            return False
        job_id = job["job_id"]
        attempt = job["attempt"]
        activity = Activity(cfg, job_id)
        activity.emit(
            "job", "retry" if attempt > 1 else "running", db=db, attempt=attempt,
            elapsed_since_queue_ms=job["elapsed_since_queue_ms"], release=os.environ.get("WEEK7_RELEASE", "local"),
        )
    request = Generate(project_id=job["project_id"], sprint_id=job["sprint_id"],
                       as_of=job["as_of"], demo_scenario=job["demo_scenario"])

    def ready(db, run_id, report_id, outcome):
        jobs.finish(db, job_id, attempt, run_id=run_id, report_id=report_id)
        activity.emit("job", outcome, db=db)

    try:
        if cfg.accounts and request.project_id == PROJECT:
            if job["requested_by"] != REQUESTER:
                raise HTTPException(403, "Release check requester required.")
            workflow = {**workflow, "provider_factory": release_provider}
        if request.demo_scenario:
            if cfg.accounts:
                raise HTTPException(422, {"message": "Demo scenarios are unavailable in account mode."})
            workflow = {**demo.options(request.demo_scenario), **workflow}
        generate_report(
            replace(cfg, model_job=job_id), job["requested_by"], request, report_id=job_id,
            before_save=lambda db: jobs.require_claim(db, job_id, attempt),
            on_saved=ready, activity=activity, **workflow,
        )
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        if detail.get("code") == "claim_lost":
            return True
        denied = exc.status_code in (403, 404)
        code = detail.get("code", "access_denied" if denied else "generation_failed")
        message = "Project access denied." if denied else detail.get("message", "Report generation failed.")
        with connect(cfg) as db:
            if jobs.finish(db, job_id, attempt, run_id=detail.get("run_id"), error=message, error_code=code):
                activity.emit("job", "failed", db=db, error_code=code)
    except Exception as exc:
        logger.error("Job %s failed (%s)", job_id, type(exc).__name__)
        with connect(cfg) as db:
            if jobs.finish(db, job_id, attempt, error="Report generation failed."):
                activity.emit("job", "failed", db=db, error_code="generation_failed")
    return True


def main():
    logging.basicConfig(level=logging.INFO)
    cfg = settings()
    if not cfg.dsn:
        raise SystemExit("Set WEEK7_DATABASE_URL before starting the worker.")
    stopping = Event()

    def request_stop(_signal, _frame):
        stopping.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logger.info("Waiting for report jobs")
    while not stopping.is_set():
        try:
            if not run_next(cfg):
                stopping.wait(1)
        except psycopg.Error as exc:
            logger.error("Queue database unavailable (%s)", type(exc).__name__)
            stopping.wait(2)
    logger.info("Worker stopped")


def check_readiness():
    cfg = settings()
    try:
        with connect(cfg) as db:
            db.execute("SELECT attempt,error_code FROM report_jobs LIMIT 0")
            db.execute("SELECT embedding FROM chunks LIMIT 0")
        if cfg.enabled:
            budget = validate_live_config(cfg)
            if budget is not None:
                with connect(budget.cfg) as db:
                    db.execute("SELECT id FROM model_reservations LIMIT 0")
    except (psycopg.Error, ValueError):
        raise SystemExit("Worker database or live-model configuration is unavailable.") from None


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check_readiness()
    else:
        main()
