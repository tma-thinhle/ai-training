import hashlib
import hmac
import secrets

from fastapi import HTTPException

DEMO_USERS = {
    "alpha-pm": ("ALPHA", "pm"),
    "alpha-member": ("ALPHA", "member"),
    "beta-pm": ("BETA", "pm"),
    "gamma-pm": ("GAMMA", "pm"),
}


def identity(db, actor: str) -> str:
    row = db.execute(
        "SELECT actor FROM users WHERE actor=%s AND active FOR SHARE",
        (actor,),
    ).fetchone()
    if not row:
        raise HTTPException(403, "User is unavailable.")
    return actor


def _password_digest(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024 * 1024)


def set_password(db, actor, password):
    if not 16 <= len(password) <= 256 or not password.isascii() or not password.isprintable():
        raise ValueError("Account passwords must be 16 to 256 printable ASCII characters.")
    salt = secrets.token_bytes(16)
    db.execute(
        """INSERT INTO account_passwords(actor,salt,digest) VALUES(%s,%s,%s)
        ON CONFLICT(actor) DO UPDATE SET salt=EXCLUDED.salt,digest=EXCLUDED.digest""",
        (actor, salt, _password_digest(password, salt)),
    )
    db.execute("UPDATE auth_sessions SET revoked_at=now() WHERE actor=%s AND revoked_at IS NULL", (actor,))


def authenticate(db, actor, password):
    if len(actor) <= 128 and len(password) <= 256:
        row = db.execute(
            "SELECT salt,digest FROM account_passwords JOIN users USING(actor) WHERE actor=%s AND active FOR SHARE",
            (actor,),
        ).fetchone()
        digest = _password_digest(password, row["salt"] if row else bytes(16))
        if hmac.compare_digest(digest, row["digest"] if row else bytes(64)) and row:
            return actor
    raise HTTPException(401, "Valid account credentials required.")


def authorize(db, actor: str, project: str, hidden=False):
    identity(db, actor)
    row = db.execute(
        "SELECT role FROM memberships WHERE actor=%s AND project_id=%s FOR SHARE", (actor, project)
    ).fetchone()
    if not row:
        raise HTTPException(404 if hidden else 403, "Unavailable project or record.")
    return actor, row["role"]
