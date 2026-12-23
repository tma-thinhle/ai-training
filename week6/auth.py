from fastapi import HTTPException

DEMO_USERS = {
    "alpha-pm": ("ALPHA", "pm"),
    "alpha-member": ("ALPHA", "member"),
    "beta-pm": ("BETA", "pm"),
    "gamma-pm": ("GAMMA", "pm"),
}


def identity(db, actor: str) -> str:
    if actor not in DEMO_USERS:
        raise HTTPException(403, "Choose a demo user and turn on Authorize.")
    row = db.execute(
        "SELECT actor FROM users WHERE actor=%s AND active FOR SHARE",
        (actor,),
    ).fetchone()
    if not row:
        raise HTTPException(403, "Demo user is unavailable.")
    return actor


def authorize(db, actor: str, project: str, hidden=False):
    identity(db, actor)
    row = db.execute(
        "SELECT role FROM memberships WHERE actor=%s AND project_id=%s FOR SHARE", (actor, project)
    ).fetchone()
    if not row:
        raise HTTPException(404 if hidden else 403, "Unavailable project or record.")
    return actor, row["role"]
