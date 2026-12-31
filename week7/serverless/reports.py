"""Transactional publishing, review and bounded queue access on DynamoDB."""

import logging
import time
from datetime import UTC, date, datetime
from uuid import uuid4

from fastapi import HTTPException

from week7.reporting.draft import validate
from week7.reporting.jobs import RECOVERABLE
from week7.reporting.models import Sections
from week7.reporting.store import TRANSITIONS

from .accounts import authorize, memberships
from .ddb import Conflict

logger = logging.getLogger(__name__)
DATA_FORMAT = 2


class ClaimBusy(RuntimeError):
    """A delivery still belongs to an active worker."""


def delivery(job):
    return job["marker"] if job["status"] == "queued" else job.get("delivery")


def when():
    return datetime.now(UTC).isoformat()


def key_time():
    return f"{time.time_ns():020d}"


class Reports:
    def __init__(self, db, *, limit=25, attempts=3, lease=120):
        self.db = db
        self.limit = limit
        self.attempts = attempts
        self.lease = lease

    def activity(self, job_id, stage, outcome, run_id=None, **details):
        stamp = time.time_ns()
        try:
            self.db.replace("JOB#" + job_id, f"EVENT#{stamp:020d}#{uuid4().hex}", {
                "event_id": stamp // 1000, "created": when(), "run_id": run_id,
                "stage": stage, "outcome": outcome, "details": details,
            })
        except Exception as error:
            logger.warning("Activity write failed for job %s (%s)", job_id, type(error).__name__)
        logger.info("job=%s run=%s stage=%s outcome=%s metrics=%s", job_id, run_id, stage, outcome, details)

    def job_view(self, job, actor):
        report = self.db.get("REPORT#" + job["job_id"]) if job["status"] == "ready" else None
        return {
            **{field: job[field] for field in (
                "job_id", "requested_by", "project_id", "sprint_id", "as_of", "created", "status",
                "attempt", "report_id", "run_id", "error",
            )},
            "submitted_to": job["project_id"] + " PM" if report and report.get("submitted") else None,
            "partial": bool(report and not report["complete"]),
            "retryable": job["requested_by"] == actor and job["status"] == "failed"
            and job["attempt"] < self.attempts and job.get("error_code") in RECOVERABLE,
        }

    def job(self, actor, job_id):
        job = self.db.get("JOB#" + job_id)
        if not job:
            raise HTTPException(404, "Job unavailable.")
        authorize(self.db, actor, job["project_id"], True)
        return job

    def queue(self, actor, offset, limit):
        entries = []
        for project in memberships(self.db, actor):
            entries.extend(self.db.query("PROJECT#" + project["project_id"], "JOB#", limit=offset + limit + 1, reverse=True))
        entries.sort(key=lambda item: item["sk"], reverse=True)
        return {
            "jobs": [self.job_view(self.db.get("JOB#" + item["job_id"]), actor)
                     for item in entries[offset:offset + limit]],
            "has_more": len(entries) > offset + limit,
        }

    def counter(self, change):
        old = self.db.get("QUEUE", "COUNT")
        amount = old["count"] if old else 0
        if amount + change > self.limit:
            raise HTTPException(429, "The report queue is full.", headers={"Retry-After": "10"})
        if amount + change < 0:
            raise RuntimeError("Inconsistent queue count")
        return self.db.put("QUEUE", "COUNT", {"count": amount + change}, old)

    def enqueue(self, actor, payload, request_key):
        request_pk = f"REQUEST#{actor}#{request_key}"
        for _ in range(8):
            account, membership = authorize(self.db, actor, payload.project_id)
            existing = self.db.get(request_pk)
            if existing:
                job = self.job(actor, existing["job_id"])
                if (job["project_id"], job["sprint_id"]) != (payload.project_id, payload.sprint_id):
                    raise HTTPException(409, "This idempotency key belongs to a different request.")
                return self.job_view(job, actor)
            job_id = str(uuid4())
            stamp = f"{key_time()}#{job_id}"
            marker = "WAIT#" + stamp
            job = {
                "job_id": job_id, "requested_by": actor, "project_id": payload.project_id,
                "sprint_id": payload.sprint_id, "as_of": date.today().isoformat(), "created": when(),
                "attempt": 0, "status": "queued", "marker": marker, "error": None, "error_code": None,
                "report_id": None, "run_id": None,
            }
            try:
                self.db.transact(self.db.guard(account), self.db.guard(membership), self.counter(1),
                                 self.db.put(request_pk, "META", {"job_id": job_id}),
                                 self.db.put("JOB#" + job_id, "META", job),
                                 self.db.put("PROJECT#" + payload.project_id, "JOB#" + stamp, {"job_id": job_id}),
                                 self.db.put("QUEUE", marker, {"job_id": job_id, "created": job["created"]}))
            except Conflict:
                continue
            self.activity(job_id, "job", "queued")
            return self.job_view(job, actor)
        raise Conflict("Queue changed concurrently")

    def retry(self, actor, job_id):
        for _ in range(8):
            prior = self.job(actor, job_id)
            account, membership = authorize(self.db, actor, prior["project_id"], True)
            if prior["requested_by"] == actor and prior["status"] in {"queued", "running"}:
                return self.job_view(prior, actor)
            if not self.job_view(prior, actor)["retryable"]:
                raise HTTPException(409, "This report cannot be retried.")
            marker = f"WAIT#{key_time()}#{job_id}"
            job = {**prior, "status": "queued", "error": None, "error_code": None, "run_id": None, "marker": marker}
            try:
                self.db.transact(self.db.guard(account), self.db.guard(membership), self.counter(1),
                                 self.db.put(prior["pk"], "META", job, prior),
                                 self.db.put("QUEUE", marker, {"job_id": job_id, "created": when()}))
            except Conflict:
                continue
            self.activity(job_id, "job", "queued")
            return self.job_view(job, actor)
        raise Conflict("Queue changed concurrently")

    def claim(self, job_id=None, dispatched=None):
        for _ in range(8):
            if job_id is not None:
                job = self.db.get("JOB#" + job_id)
                if not job or job["status"] not in {"queued", "running"} or delivery(job) != dispatched:
                    return None
                if job["status"] == "running" and job["expires"] > int(time.time()):
                    raise ClaimBusy(job_id)
                marker = self.db.get("QUEUE", job["marker"])
                if not marker:
                    raise Conflict("Job marker unavailable")
            else:
                expired = self.db.query("QUEUE", "LEASE#", limit=1)
                marker = expired[0] if expired and expired[0]["expires"] <= int(time.time()) else None
                if not marker:
                    queued = self.db.query("QUEUE", "WAIT#", limit=1)
                    if not queued:
                        return None
                    marker = queued[0]
                job = self.db.get("JOB#" + marker["job_id"])
                if not job or job["marker"] != marker["sk"]:
                    continue
            if job["attempt"] >= self.attempts:
                if job_id is not None:
                    raise ClaimBusy(job_id)
                self.finish(job, error="Worker retry limit reached.", code="worker_retry_limit")
                continue
            expires = int(time.time()) + self.lease
            lease = f"LEASE#{expires:020d}#{job['job_id']}#{uuid4().hex}"
            updated = {**job, "marker": lease, "status": "running", "attempt": job["attempt"] + 1,
                       "started": when(), "expires": expires, "delivery": delivery(job)}
            try:
                self.db.transact(self.db.put(job["pk"], "META", updated, job), self.db.delete(marker),
                                 self.db.put("QUEUE", lease, {"job_id": job["job_id"], "expires": expires}),
                                 *([self.counter(-1)] if job["status"] == "queued" else []))
            except Conflict:
                continue
            self.activity(job["job_id"], "job", "running", attempt=updated["attempt"])
            # Do not adopt a different invocation's lease if this process was suspended.
            current = self.db.get(job["pk"])
            if current and current["marker"] == lease and current["attempt"] == updated["attempt"]:
                return current
        if job_id is not None:
            raise Conflict("Unable to claim the delivered job")
        return None

    def deadletter(self, job_id, dispatched):
        job = self.db.get("JOB#" + job_id)
        if not job or job["status"] not in {"queued", "running"} or delivery(job) != dispatched:
            return False
        if job["status"] == "running":
            if job["expires"] > int(time.time()):
                raise ClaimBusy(job_id)
            if not self.finish(job, error="Worker retry limit reached.", code="worker_retry_limit"):
                raise Conflict("Job changed while finalizing")
            return True
        marker = self.db.get("QUEUE", job["marker"])
        if not marker:
            raise Conflict("Job marker unavailable")
        self.db.transact(self.counter(-1), self.db.delete(marker), self.db.put(job["pk"], "META", {
            **job, "marker": None, "status": "failed", "error": "Worker retry limit reached.",
            "error_code": "worker_retry_limit",
        }, job))
        self.activity(job_id, "job", "failed", error_code="worker_retry_limit")
        return True

    def finish(self, lease, *, run=None, sections=None, evidence=None, error=None, code=None):
        job_id = lease["job_id"]
        job = self.db.get("JOB#" + job_id)
        if not job or (job["status"], job["marker"], job["attempt"]) != (
            "running", lease["marker"], lease["attempt"]
        ):
            return False
        marker = self.db.get("QUEUE", job["marker"])
        if not marker:
            return False
        changes = [self.db.delete(marker)]
        report_id = job_id if sections is not None else None
        if run:
            changes.append(self.db.put("RUN#" + str(run["run_id"]), "META", run))
        if report_id:
            account, membership = authorize(self.db, job["requested_by"], job["project_id"])
            created = when()
            list_key = f"REPORT#{key_time()}#{report_id}"
            report = {
                "id": report_id, "run_id": str(run["run_id"]), "project_id": job["project_id"], "creator": job["requested_by"],
                "sprint_id": job["sprint_id"], "as_of": job["as_of"], "mode": run["mode"], "revision": 1,
                "state": "draft", "complete": run["outcome"] == "ok", "created": created, "updated": created,
                "title": f"{job['project_id']} weekly status — {job['as_of']}", "warnings": run["warnings"],
                "format_version": DATA_FORMAT, "list_key": list_key,
            }
            pk = "REPORT#" + report_id
            changes.extend([
                self.db.guard(account), self.db.guard(membership),
                self.db.put(pk, "META", report),
                self.db.put(pk, "VERSION#0000000001", {"sections": sections.model_dump(mode="json")}),
                self.db.put(pk, "EVIDENCE", {"evidence": evidence}),
                self.db.put("PROJECT#" + job["project_id"], list_key, {"id": report_id}),
            ])
        changes.append(self.db.put(job["pk"], "META", {
            **job, "marker": None, "status": "failed" if error else "ready", "error": error,
            "error_code": code, "run_id": str(run["run_id"]) if run else None, "report_id": report_id,
        }, job))
        try:
            self.db.transact(*changes)
        except Conflict:
            return False
        self.activity(job_id, "job", "failed" if error else "ready", str(run["run_id"]) if run else None,
                      **({"error_code": code} if code else {}))
        return True

    def recent(self, actor, project):
        authorize(self.db, actor, project)
        fields = ("id", "sprint_id", "as_of", "state", "revision", "updated", "created", "creator", "complete", "title")
        rows = (self.db.get("REPORT#" + item["id"])
                for item in self.db.query("PROJECT#" + project, "REPORT#", limit=30, reverse=True))
        return [{field: report[field] for field in fields} for report in rows]

    def lookup(self, actor, report_id):
        report = self.db.get("REPORT#" + report_id)
        if not report:
            raise HTTPException(404, "Unavailable project or record.")
        return report, *authorize(self.db, actor, report["project_id"], True)

    @staticmethod
    def actions(report, actor, role):
        result = [
            name for name, (state, _) in TRANSITIONS.items()
            if report["complete"] and report["state"] == state
            and (actor == report["creator"] if name == "submit" else role == "pm")
            and not (name == "approve" and actor == report["creator"])
        ]
        return result + (["edit"] if report["state"] in ("draft", "rejected", "approved") else [])

    def read(self, actor, report_id):
        report, _, member = self.lookup(actor, report_id)
        pk = report["pk"]
        revision = report["revision"]
        history = self.db.query(pk, "EVENT#")
        # Filter records generated by any commit that raced the metadata snapshot.
        events = [{k: v for k, v in event.items() if k not in ("pk", "sk", "etag", "event_order")}
                  for event in history if event["event_order"] <= report.get("event_order", 0)]
        receipt = report.get("receipt")
        return {**{k: v for k, v in report.items() if k not in (
                    "pk", "sk", "etag", "event_order", "approved", "approval", "format_version", "list_key", "submitted", "receipt")},
                "sections": self.db.get(pk, f"VERSION#{revision:010d}")["sections"],
                "evidence": self.db.get(pk, "EVIDENCE")["evidence"], "history": events,
                "receipt": receipt, "actions": self.actions(report, actor, member["role"])}

    def change(self, actor, report_id, action, payload):
        report, account, member = self.lookup(actor, report_id)
        pk, revision, state = report["pk"], report["revision"], report["state"]
        if payload.expected_revision != revision:
            raise HTTPException(409, "The report has a newer revision.")
        if action not in {"submit", "edit"} and member["role"] != "pm" or (
            action == "submit" and actor != report["creator"] or action == "approve" and actor == report["creator"]
        ):
            raise HTTPException(403, "Report action requires the author or an independent project PM.")
        if action == "send" and state == "sent":
            return self.read(actor, report_id)
        if action not in self.actions(report, actor, member["role"]):
            raise HTTPException(409, "Action unavailable for this report.")
        updated = {**report, "updated": when(), "event_order": report.get("event_order", 0) + 1}
        changes = [self.db.guard(account), self.db.guard(member)]
        approval = report.get("approval") if report.get("format_version") == DATA_FORMAT else report.get("approved")
        updated.pop("approved", None)
        updated.update(format_version=DATA_FORMAT, approval=approval)
        if action == "edit":
            if payload.expected_state != state:
                raise HTTPException(409, "The report has changed state.")
            baseline = self.db.get(pk, f"VERSION#{revision:010d}")
            evidence = self.db.get(pk, "EVIDENCE")["evidence"]
            try:
                validate(payload.sections, evidence, Sections.model_validate(baseline["sections"]))
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            revision += 1
            updated.update(state="draft", revision=revision, title=payload.title or report["title"], approval=None)
            changes.append(self.db.put(pk, f"VERSION#{revision:010d}", {"sections": payload.sections.model_dump(mode="json")}))
        else:
            updated["state"] = TRANSITIONS[action][1]
        sequence = updated["event_order"]
        if action == "approve":
            updated["approval"] = {"revision": revision, "actor": actor, "event_id": sequence}
        if action == "submit":
            updated["submitted"] = True
        if action == "send":
            approved = approval
            if not approved or approved["revision"] != revision or approved["actor"] == report["creator"]:
                raise HTTPException(409, "Peer approval of this revision is required.")
            updated["receipt"] = {"revision": revision, "approval": approved["event_id"], "sender": actor,
                                  "destination": "Local simulation", "created": updated["updated"]}
        if report.get("list_key"):
            index = self.db.get("PROJECT#" + report["project_id"], report["list_key"])
            if index:
                updated["list_key"] = f"REPORT#{key_time()}#{report_id}"
                changes.extend((self.db.delete(index), self.db.put(index["pk"], updated["list_key"], {"id": report_id})))
        changes.extend([self.db.put(pk, "META", updated, report), self.db.put(pk, f"EVENT#{sequence:010d}", {
            "event_id": sequence, "event_order": sequence, "revision": revision, "actor": actor,
            "action": action, "previous": state, "state": updated["state"], "created": updated["updated"],
            "reason": getattr(payload, "reason", None),
        })])
        try:
            self.db.transact(*changes)
        except Conflict:
            raise HTTPException(409, "The report changed. Reload before retrying.") from None
        return self.read(actor, report_id)
