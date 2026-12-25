"""Sanitized, per-job events for the worker log and Queue Activity."""

import json
import logging
from datetime import datetime
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from ..db import connect
from .models import Model

logger = logging.getLogger(__name__)


class Event(Model):
    event_id: int
    run_id: UUID | None
    created: datetime
    stage: str
    outcome: str
    details: dict[str, int | str]


def read(db, job_id):
    return db.execute(
        """SELECT event_id,run_id,created,stage,outcome,details
        FROM report_job_events WHERE job_id=%s ORDER BY event_id""",
        (job_id,),
    ).fetchall()


def record(db, job_id, run_id, stage, outcome, details):
    db.execute(
        """INSERT INTO report_job_events(job_id,run_id,stage,outcome,details)
        VALUES(%s,%s,%s,%s,%s)""",
        (job_id, run_id, stage, outcome, Jsonb(details)),
    )
    logger.log(
        logging.ERROR if outcome == "failed" else logging.WARNING if outcome in ("retry", "partial") else logging.INFO,
        "%s",
        json.dumps(dict(job_id=str(job_id), run_id=str(run_id) if run_id else None,
                        stage=stage, outcome=outcome, **details)),
    )


def record_best_effort(db, job_id, run_id, stage, outcome, details):
    try:
        with db.transaction():
            record(db, job_id, run_id, stage, outcome, details)
    except psycopg.Error as exc:
        logger.warning("Job %s activity write failed (%s)", job_id, type(exc).__name__)
        db.execute("UPDATE report_jobs SET telemetry_gap=true WHERE job_id=%s AND NOT telemetry_gap", (job_id,))


class Activity:
    def __init__(self, cfg, job_id):
        self.cfg = cfg
        self.job_id = job_id
        self.run_id = None
        self.gap = False

    def _record(self, db, stage, outcome, details):
        if self.gap:
            db.execute("UPDATE report_jobs SET telemetry_gap=true WHERE job_id=%s AND NOT telemetry_gap", (self.job_id,))
        record_best_effort(db, self.job_id, self.run_id, stage, outcome, details)

    def emit(self, stage, outcome, *, db=None, **details):
        if db is not None:
            self._record(db, stage, outcome, details)
            return
        try:
            with connect(self.cfg) as db:
                self._record(db, stage, outcome, details)
        except psycopg.Error as exc:
            self.gap = True
            logger.warning("Job %s activity write failed (%s)", self.job_id, type(exc).__name__)
