from uuid import uuid4

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..auth import authorize
from .draft import validate
from .models import Sections

TRANSITIONS = {
    "submit": ("draft", "awaiting_review"),
    "approve": ("awaiting_review", "approved"),
    "reject": ("awaiting_review", "rejected"),
    "send": ("approved", "sent"),
}


def save_run(db, run, sections=None, evidence=None):
    db.execute(
        """INSERT INTO runs(run_id,actor,project_id,sprint_id,as_of,mode,outcome,duration_ms,steps,warnings)
        VALUES(%(run_id)s,%(actor)s,%(project_id)s,%(sprint_id)s,%(as_of)s,%(mode)s,%(outcome)s,%(duration_ms)s,%(steps)s,%(warnings)s)""",
        {**run, "steps": Jsonb(run["steps"]), "warnings": Jsonb(run["warnings"])},
    )
    if sections is None:
        return
    rid = uuid4()
    db.execute(
        "INSERT INTO reports(id,run_id,project_id,creator,complete,evidence) VALUES(%s,%s,%s,%s,%s,%s)",
        (
            rid,
            run["run_id"],
            run["project_id"],
            run["actor"],
            run["outcome"] == "ok",
            Jsonb(evidence),
        ),
    )
    version(db, rid, 1, sections, run["actor"])
    return rid


def version(db, rid, revision, sections, actor):
    db.execute(
        "INSERT INTO report_versions(id,revision,sections,editor) VALUES(%s,%s,%s,%s)",
        (rid, revision, Jsonb(sections.model_dump()), actor),
    )


def lookup(db, actor, rid, lock=False):
    row = db.execute(
        "SELECT * FROM reports WHERE id=%s" + (" FOR UPDATE" if lock else " FOR SHARE"), (rid,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Unavailable project or record.")
    _, role = authorize(db, actor, row["project_id"], True)
    return row, actor, role


def read(db, actor, rid):
    row, _, role = lookup(db, actor, rid)
    details = db.execute(
        """SELECT sprint_id,as_of,mode,warnings,sections FROM runs,report_versions
        WHERE run_id=%s AND id=%s AND revision=%s""",
        (row["run_id"], rid, row["revision"]),
    ).fetchone()
    actions = [
        name
        for name, (state, _) in TRANSITIONS.items()
        if row["complete"] and row["state"] == state and (name == "submit" or role == "pm")
    ]
    if role == "pm" and row["state"] != "sent":
        actions.append("edit")
    history = db.execute(
        "SELECT * FROM review_events WHERE id=%s ORDER BY event_id", (rid,)
    ).fetchall()
    receipt = db.execute("SELECT * FROM send_receipts WHERE id=%s", (rid,)).fetchone()
    return {**row, **details, "actions": actions, "history": history, "receipt": receipt}


def change(db, actor, rid, action, payload):
    report, actor, role = lookup(db, actor, rid, True)
    state = report["state"]
    rev = report["revision"]
    if action != "submit" and role != "pm":
        raise HTTPException(403, "Project PM required.")
    if payload.expected_revision != rev:
        raise HTTPException(409, "Revision changed. Reload the report.")
    if action == "send" and state == "sent":
        return read(db, actor, rid)
    if action == "edit":
        if state == "sent" or payload.expected_state != state:
            raise HTTPException(409, "State changed. Reload the report.")
        original = db.execute(
            "SELECT sections FROM report_versions WHERE id=%s AND revision=1", (rid,)
        ).fetchone()
        try:
            validate(
                payload.sections, report["evidence"], Sections.model_validate(original["sections"])
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        rev += 1
        version(db, rid, rev, payload.sections, actor)
        target = "draft"
    else:
        required, target = TRANSITIONS[action]
        if not report["complete"] or state != required:
            raise HTTPException(409, "Action unavailable for this report.")
        if action == "send":
            approval = db.execute(
                "SELECT event_id FROM review_events WHERE id=%s AND revision=%s AND action='approve'",
                (rid, rev),
            ).fetchone()
            if not approval:
                raise HTTPException(409, "Approval required.")
            db.execute(
                "INSERT INTO send_receipts(id,revision,approval,sender) VALUES(%s,%s,%s,%s)",
                (rid, rev, approval["event_id"], actor),
            )
    db.execute(
        "UPDATE reports SET state=%s,revision=%s,updated=now() WHERE id=%s", (target, rev, rid)
    )
    db.execute(
        """INSERT INTO review_events(id,revision,actor,previous,state,action,reason)
        VALUES(%s,%s,%s,%s,%s,%s,%s)""",
        (rid, rev, actor, state, target, action, getattr(payload, "reason", None)),
    )
    return read(db, actor, rid)
