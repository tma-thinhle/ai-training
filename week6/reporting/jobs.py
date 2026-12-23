from datetime import date, datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException

from ..auth import authorize
from . import activity
from .models import DemoScenario, Model


class QueueEntry(Model):
    job_id: UUID
    requested_by: str
    project_id: str
    sprint_id: int
    status: Literal["queued", "running", "ready", "failed"]
    created: datetime
    submitted_to: str | None
    partial: bool = False


class Job(QueueEntry):
    as_of: date
    report_id: UUID | None
    run_id: UUID | None
    error: str | None
    demo_scenario: DemoScenario | None = None


class JobActivity(Model):
    job: Job
    events: list[activity.Event]


class QueuePage(Model):
    jobs: list[QueueEntry]
    has_more: bool


QUEUE_FIELDS = """j.job_id,j.requested_by,j.project_id,j.sprint_id,j.status,j.created,
    CASE WHEN EXISTS (
        SELECT 1 FROM review_events e WHERE e.id=j.report_id AND e.action='submit'
    ) THEN j.project_id || ' PM' END AS submitted_to,
    EXISTS (SELECT 1 FROM reports r WHERE r.id=j.report_id AND NOT r.complete) AS partial"""


def enqueue(db, actor, payload, request_key):
    authorize(db, actor, payload.project_id)
    created = db.execute(
        """INSERT INTO report_jobs(job_id,requested_by,project_id,sprint_id,as_of,request_key,demo_scenario)
        VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(requested_by,request_key) DO NOTHING RETURNING job_id""",
        (uuid4(), actor, payload.project_id, payload.sprint_id, payload.as_of, request_key, payload.demo_scenario),
    ).fetchone()
    if created:
        activity.record(db, created["job_id"], None, "job", "queued", {})
    row = db.execute(
        "SELECT job_id,project_id,sprint_id,demo_scenario FROM report_jobs WHERE requested_by=%s AND request_key=%s",
        (actor, request_key),
    ).fetchone()
    if (row["project_id"], row["sprint_id"], row["demo_scenario"]) != (
        payload.project_id, payload.sprint_id, payload.demo_scenario
    ):
        raise HTTPException(409, "This idempotency key belongs to a different request.")
    return read(db, actor, row["job_id"])


def read(db, actor, job_id):
    row = db.execute(
        f"""SELECT {QUEUE_FIELDS},j.as_of,j.report_id,j.run_id,j.error,j.demo_scenario
        FROM report_jobs j WHERE j.job_id=%s""",
        (job_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Job unavailable.")
    authorize(db, actor, row["project_id"], True)
    return row


def recent(db, offset, limit):
    rows = db.execute(
        f"""SELECT {QUEUE_FIELDS} FROM report_jobs j
        ORDER BY j.created DESC,j.job_id DESC LIMIT %s OFFSET %s""",
        (limit + 1, offset),
    ).fetchall()
    return {"jobs": rows[:limit], "has_more": len(rows) > limit}


def claim(db, job_id=None):
    target = "AND job_id=%s" if job_id is not None else ""
    return db.execute(
        f"""WITH waiting AS (
            SELECT job_id FROM report_jobs WHERE status='queued' {target}
            ORDER BY created,job_id LIMIT 1 FOR UPDATE SKIP LOCKED
        )
        UPDATE report_jobs j SET status='running',started=clock_timestamp()
        FROM waiting WHERE j.job_id=waiting.job_id
        RETURNING j.job_id,j.requested_by,j.project_id,j.sprint_id,j.as_of,j.demo_scenario""",
        (job_id,) if job_id is not None else (),
    ).fetchone()


def finish(db, job_id, *, report_id=None, run_id=None, error=None):
    db.execute(
        """UPDATE report_jobs SET status=%s,report_id=%s,run_id=%s,error=%s,finished=clock_timestamp()
        WHERE job_id=%s AND status='running'""",
        ("failed" if error else "ready", report_id, run_id, error, job_id),
    )
