"""Run queued Week 6 reports in a separate process."""

import logging
import time

import psycopg
from fastapi import HTTPException

from .db import connect
from .reporting import demo, jobs
from .reporting.activity import Activity
from .reporting.models import Generate
from .reporting.workflow import generate_report
from .settings import settings

logger = logging.getLogger(__name__)


def run_next(cfg, *, job_id=None, **workflow):
    with connect(cfg) as db:
        job = jobs.claim(db, job_id)
        if job is None:
            return False
        job_id = job["job_id"]
        activity = Activity(cfg, job_id)
        activity.emit("job", "running", db=db)
    request = Generate(project_id=job["project_id"], sprint_id=job["sprint_id"],
                       as_of=job["as_of"], demo_scenario=job["demo_scenario"])

    def ready(db, run_id, report_id, outcome):
        jobs.finish(db, job_id, run_id=run_id, report_id=report_id)
        activity.emit("job", outcome, db=db)

    try:
        if request.demo_scenario:
            workflow = {**demo.options(request.demo_scenario), **workflow}
        generate_report(cfg, job["requested_by"], request, on_saved=ready, activity=activity, **workflow)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        denied = exc.status_code in (403, 404)
        message = "Project access denied." if denied else detail.get("message", "Report generation failed.")
        with connect(cfg) as db:
            jobs.finish(db, job_id, run_id=detail.get("run_id"), error=message)
            activity.emit("job", "failed", db=db,
                          error_code=detail.get("code", "access_denied" if denied else "generation_failed"))
    except Exception as exc:
        logger.error("Job %s failed (%s)", job_id, type(exc).__name__)
        with connect(cfg) as db:
            jobs.finish(db, job_id, error="Report generation failed.")
            activity.emit("job", "failed", db=db, error_code="generation_failed")
    return True


def main():
    logging.basicConfig(level=logging.INFO)
    cfg = settings()
    if not cfg.dsn:
        raise SystemExit("Set WEEK6_DATABASE_URL before starting the worker.")
    logger.info("Waiting for report jobs")
    try:
        while True:
            try:
                if not run_next(cfg):
                    time.sleep(1)
            except psycopg.Error as exc:
                logger.error("Queue database unavailable (%s)", type(exc).__name__)
                time.sleep(2)
    except KeyboardInterrupt:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
