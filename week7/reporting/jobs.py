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
    attempt: int = 0
    as_of: date
    report_id: UUID | None
    run_id: UUID | None
    error: str | None
    demo_scenario: DemoScenario | None = None
    retryable: bool = False
    telemetry_gap: bool = False


class JobActivity(Model):
    job: Job
    events: list[activity.Event]


class QueuePage(Model):
    jobs: list[QueueEntry]
    has_more: bool


class AccountQueueEntry(QueueEntry):
    attempt: int


class AccountQueuePage(QueuePage):
    jobs: list[AccountQueueEntry]


QUEUE_FIELDS = """j.job_id,j.requested_by,j.project_id,j.sprint_id,j.status,j.created,
    CASE WHEN EXISTS (
        SELECT 1 FROM review_events e WHERE e.id=j.report_id AND e.action='submit'
    ) THEN j.project_id || ' PM' END AS submitted_to,
    EXISTS (SELECT 1 FROM reports r WHERE r.id=j.report_id AND NOT r.complete) AS partial"""
RECOVERABLE = ("jira_timeout", "jira_network_error", "jira_rate_limited", "jira_unavailable",
               "draft_unavailable", "deadline_exceeded", "model_budget_blocked")


def require_queue_space(db, max_queued):
    if max_queued > 0 and db.execute(
        "SELECT count(*) AS queued FROM report_jobs WHERE status='queued'",
    ).fetchone()["queued"] >= max_queued:
        raise HTTPException(429, "The report queue is full. Try again shortly.", headers={"Retry-After": "10"})


def enqueue(db, actor, payload, request_key, *, max_queued=0):
    authorize(db, actor, payload.project_id)
    if max_queued > 0:
        db.execute("SELECT pg_advisory_xact_lock(7007,1)")
        existing = db.execute(
            "SELECT 1 FROM report_jobs WHERE requested_by=%s AND request_key=%s", (actor, request_key),
        ).fetchone()
        if existing is None:
            require_queue_space(db, max_queued)
    created = db.execute(
        """INSERT INTO report_jobs(job_id,requested_by,project_id,sprint_id,as_of,request_key,demo_scenario)
        VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(requested_by,request_key) DO NOTHING RETURNING job_id""",
        (uuid4(), actor, payload.project_id, payload.sprint_id, payload.as_of, request_key, payload.demo_scenario),
    ).fetchone()
    if created:
        activity.record_best_effort(db, created["job_id"], None, "job", "queued", {})
    row = db.execute(
        "SELECT job_id,project_id,sprint_id,demo_scenario FROM report_jobs WHERE requested_by=%s AND request_key=%s",
        (actor, request_key),
    ).fetchone()
    if (row["project_id"], row["sprint_id"], row["demo_scenario"]) != (
        payload.project_id, payload.sprint_id, payload.demo_scenario
    ):
        raise HTTPException(409, "This idempotency key belongs to a different request.")
    return read(db, actor, row["job_id"])


def read(db, actor, job_id, *, max_attempts=0):
    row = db.execute(
        f"""SELECT {QUEUE_FIELDS},j.as_of,j.report_id,j.run_id,j.error,j.demo_scenario,j.telemetry_gap,j.attempt,
        COALESCE(j.requested_by=%s AND j.status='failed' AND j.attempt<%s AND j.error_code=ANY(%s),false) AS retryable
        FROM report_jobs j WHERE j.job_id=%s""",
        (actor, max_attempts, list(RECOVERABLE), job_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Job unavailable.")
    authorize(db, actor, row["project_id"], True)
    return row


def retry(db, actor, job_id, *, max_attempts, max_queued):
    db.execute("SELECT pg_advisory_xact_lock(7007,1)")
    locked = db.execute("SELECT 1 FROM report_jobs WHERE job_id=%s FOR UPDATE", (job_id,)).fetchone()
    if locked is None:
        raise HTTPException(404, "Job unavailable.")
    previous = read(db, actor, job_id, max_attempts=max_attempts)
    if previous["requested_by"] == actor and previous["status"] in ("queued", "running"):
        return previous
    if not previous["retryable"]:
        raise HTTPException(409, "This report cannot be retried.")
    require_queue_space(db, max_queued)
    db.execute(
        """UPDATE report_jobs SET status='queued',started=NULL,finished=NULL,error=NULL,error_code=NULL,run_id=NULL
        WHERE job_id=%s""", (job_id,),
    )
    activity.record_best_effort(db, job_id, None, "job", "queued", {})
    return read(db, actor, job_id, max_attempts=max_attempts)


def recent(db, offset, limit, *, actor=None):
    scope = "WHERE EXISTS (SELECT 1 FROM memberships m WHERE m.actor=%s AND m.project_id=j.project_id)" if actor else ""
    fields = QUEUE_FIELDS + ",j.attempt" if actor else QUEUE_FIELDS
    rows = db.execute(
        f"""SELECT {fields} FROM report_jobs j {scope}
        ORDER BY j.created DESC,j.job_id DESC LIMIT %s OFFSET %s""",
        (actor, limit + 1, offset) if actor else (limit + 1, offset),
    ).fetchall()
    return {"jobs": rows[:limit], "has_more": len(rows) > limit}


def claim(db, job_id=None, *, lease_seconds=120, max_attempts=3):
    expired = db.execute(
        """WITH exhausted AS (
            SELECT job_id FROM report_jobs WHERE status='running' AND attempt >= %s
            AND COALESCE(started,created) <= clock_timestamp() - make_interval(secs => %s)
            ORDER BY started,job_id LIMIT 25 FOR UPDATE SKIP LOCKED
        )
        UPDATE report_jobs j SET status='failed',error='Worker retry limit reached.',
            error_code='worker_retry_limit',finished=clock_timestamp()
        FROM exhausted WHERE j.job_id=exhausted.job_id RETURNING j.job_id,j.attempt""",
        (max_attempts, lease_seconds),
    ).fetchall()
    for row in expired:
        activity.record_best_effort(db, row["job_id"], None, "job", "failed", {
            "attempt": row["attempt"], "error_code": "worker_retry_limit",
        })
    target = "AND job_id=%s" if job_id is not None else ""
    return db.execute(
        f"""WITH waiting AS (
            SELECT job_id FROM report_jobs WHERE attempt < %s AND
                (status='queued' OR (status='running' AND
                    COALESCE(started,created) <= clock_timestamp() - make_interval(secs => %s))) {target}
            ORDER BY created,job_id LIMIT 1 FOR UPDATE SKIP LOCKED
        )
        UPDATE report_jobs j SET status='running',started=clock_timestamp(),attempt=j.attempt+1
        FROM waiting WHERE j.job_id=waiting.job_id
        RETURNING j.job_id,j.requested_by,j.project_id,j.sprint_id,j.as_of,j.demo_scenario,j.attempt,
            (EXTRACT(EPOCH FROM (j.started-j.created))*1000)::bigint AS elapsed_since_queue_ms""",
        (max_attempts, lease_seconds, job_id) if job_id is not None else (max_attempts, lease_seconds),
    ).fetchone()


def require_claim(db, job_id, attempt):
    if not db.execute(
        "SELECT 1 FROM report_jobs WHERE job_id=%s AND attempt=%s AND status='running' FOR UPDATE",
        (job_id, attempt),
    ).fetchone():
        raise HTTPException(409, {"code": "claim_lost"})


def finish(db, job_id, attempt, *, report_id=None, run_id=None, error=None, error_code=None):
    return db.execute(
        """UPDATE report_jobs SET status=%s,report_id=%s,run_id=%s,error=%s,error_code=%s,finished=clock_timestamp()
        WHERE job_id=%s AND attempt=%s AND status='running'""",
        ("failed" if error else "ready", report_id, run_id, error, error_code, job_id, attempt),
    ).rowcount == 1
