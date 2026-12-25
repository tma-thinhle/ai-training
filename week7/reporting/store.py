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
    rid = run.get("report_id") or uuid4()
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


def version(db, rid, revision, sections, actor, title=""):
    db.execute(
        "INSERT INTO report_versions(id,revision,sections,editor,title) VALUES(%s,%s,%s,%s,%s)",
        (rid, revision, Jsonb(sections.model_dump()), actor, title),
    )


def lookup(db, actor, rid, lock=False):
    row = db.execute(
        "SELECT * FROM reports WHERE id=%s" + (" FOR UPDATE" if lock else " FOR SHARE"), (rid,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Unavailable project or record.")
    _, role = authorize(db, actor, row["project_id"], True)
    return row, actor, role


def read(db, actor, rid, require_peer=False):
    row, _, role = lookup(db, actor, rid)
    details = db.execute(
        """SELECT sprint_id,as_of,mode,warnings,sections,title FROM runs,report_versions
        WHERE run_id=%s AND id=%s AND revision=%s""",
        (row["run_id"], rid, row["revision"]),
    ).fetchone()
    actions = [
        name
        for name, (state, _) in TRANSITIONS.items()
        if row["complete"]
        and row["state"] == state
        and (actor == row["creator"] if name == "submit" else role == "pm")
        and not (require_peer and name == "approve" and actor == row["creator"])
    ]
    if row["state"] in ("draft", "rejected") or (require_peer and row["state"] == "approved"):
        actions.append("edit")
    history = db.execute(
        "SELECT * FROM review_events WHERE id=%s ORDER BY event_id", (rid,)
    ).fetchall()
    receipt = db.execute("SELECT * FROM send_receipts WHERE id=%s", (rid,)).fetchone()
    details["title"] = details["title"] or f"{row['project_id']} weekly status — {details['as_of']}"
    return {**row, **details, "actions": actions, "history": history, "receipt": receipt}


def change(db, actor, rid, action, payload, *, require_peer=False):
    report, actor, role = lookup(db, actor, rid, True)
    state = report["state"]
    rev = report["revision"]
    if action == "submit" and actor != report["creator"]:
        raise HTTPException(403, "Only the report creator can submit.")
    if action not in ("edit", "submit") and role != "pm":
        raise HTTPException(403, "Project PM required.")
    if require_peer and action == "approve" and actor == report["creator"]:
        raise HTTPException(403, "Another project PM must approve this report.")
    if payload.expected_revision != rev:
        raise HTTPException(409, "The report has a newer revision.")
    if action == "send" and state == "sent":
        return read(db, actor, rid, require_peer)
    if action == "edit":
        editable = state in ("draft", "rejected") or (require_peer and state == "approved")
        if not editable or payload.expected_state != state:
            raise HTTPException(409, "Editing is locked during review and after approval.")
        current = db.execute(
            "SELECT title,sections FROM report_versions WHERE id=%s AND revision=%s", (rid, rev)
        ).fetchone()
        try:
            validate(
                payload.sections,
                report["evidence"],
                Sections.model_validate(current["sections"]),
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        rev += 1
        version(
            db,
            rid,
            rev,
            payload.sections,
            actor,
            payload.title if payload.title is not None else current["title"],
        )
        target = "draft"
    else:
        required, target = TRANSITIONS[action]
        if not report["complete"] or state != required:
            raise HTTPException(409, "Action unavailable for this report.")
        if action == "send":
            approval = db.execute(
                """SELECT event_id FROM review_events WHERE id=%s AND revision=%s AND action='approve'
                AND (NOT %s OR actor <> %s)""",
                (rid, rev, require_peer, report["creator"]),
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
    return read(db, actor, rid, require_peer)
