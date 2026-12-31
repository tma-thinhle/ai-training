"""First-party browser sessions using opaque, server-revocable tokens."""

import hashlib
import secrets
from datetime import timedelta
from uuid import uuid4

ACCESS_SECONDS = 600
REFRESH_SECONDS = 86400
SESSION_SECONDS = 604800
LOGIN_SECONDS = 600
LOGIN_LIMIT = 8


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).digest()


def allow_login(db, username):
    # Bound cleanup work per request and avoid storing submitted usernames.
    db.execute("""DELETE FROM auth_attempts WHERE subject IN (
        SELECT subject FROM auth_attempts WHERE until_at <= now() ORDER BY until_at LIMIT 50)""")
    row = db.execute(
        """INSERT INTO auth_attempts(subject, attempts, until_at)
           VALUES(%s, 1, now() + %s)
           ON CONFLICT (subject) DO UPDATE SET
               attempts = CASE WHEN auth_attempts.until_at <= now() THEN 1 ELSE auth_attempts.attempts + 1 END,
               until_at = CASE WHEN auth_attempts.until_at <= now() THEN EXCLUDED.until_at ELSE auth_attempts.until_at END
           WHERE auth_attempts.until_at <= now() OR auth_attempts.attempts < %s
           RETURNING attempts""",
        (digest(username), timedelta(seconds=LOGIN_SECONDS), LOGIN_LIMIT),
    ).fetchone()
    return row is not None


def clear_attempts(db, username):
    db.execute("DELETE FROM auth_attempts WHERE subject=%s", (digest(username),))


def issue(db, family):
    access, refresh = (secrets.token_urlsafe(32) for _ in range(2))
    for kind, value, seconds in (("access", access, ACCESS_SECONDS), ("refresh", refresh, REFRESH_SECONDS)):
        db.execute(
            """INSERT INTO auth_tokens(digest, session_id, kind, expires_at)
               SELECT %s, id, %s, LEAST(expires_at, now() + %s) FROM auth_sessions WHERE id=%s""",
            (digest(value), kind, timedelta(seconds=seconds), family),
        )
    return access, refresh


def start(db, actor):
    db.execute("""DELETE FROM auth_sessions WHERE id IN (
        SELECT id FROM auth_sessions WHERE expires_at <= now() ORDER BY expires_at LIMIT 20)""")
    family = uuid4()
    db.execute("INSERT INTO auth_sessions(id, actor, expires_at) VALUES(%s,%s,now() + %s)",
               (family, actor, timedelta(seconds=SESSION_SECONDS)))
    return issue(db, family)


def current_actor(db, access):
    if not access or len(access) != 43:
        return None
    row = db.execute(
        """SELECT s.actor FROM auth_tokens t JOIN auth_sessions s ON s.id=t.session_id
           JOIN users u ON u.actor=s.actor
           WHERE t.digest=%s AND t.kind='access' AND t.expires_at > now()
             AND s.expires_at > now() AND s.revoked_at IS NULL AND u.active""",
        (digest(access),),
    ).fetchone()
    return row["actor"] if row else None


def revoke(db, family):
    db.execute("UPDATE auth_sessions SET revoked_at=now() WHERE id=%s AND revoked_at IS NULL", (family,))


def rotate(db, refresh):
    if not refresh or len(refresh) != 43:
        return None
    key = digest(refresh)
    family = db.execute("SELECT session_id FROM auth_tokens WHERE digest=%s AND kind='refresh'", (key,)).fetchone()
    if not family:
        return None
    session_id = family["session_id"]
    session = db.execute(
        """SELECT s.revoked_at, u.active, s.expires_at > now() AS valid FROM auth_sessions s
           JOIN users u ON u.actor=s.actor WHERE s.id=%s FOR UPDATE OF s""", (session_id,),
    ).fetchone()
    if not session or not session["active"] or not session["valid"] or session["revoked_at"]:
        return None
    token = db.execute(
        "SELECT used_at, expires_at > now() AS valid FROM auth_tokens WHERE digest=%s", (key,),
    ).fetchone()
    if token["used_at"]:
        revoke(db, session_id)
        return None
    if not token["valid"]:
        return None
    db.execute("UPDATE auth_tokens SET used_at=now() WHERE digest=%s", (key,))
    return issue(db, session_id)


def logout(db, refresh, access):
    for kind, value in (("refresh", refresh), ("access", access)):
        if value and len(value) == 43:
            token = db.execute("SELECT session_id FROM auth_tokens WHERE digest=%s AND kind=%s",
                               (digest(value), kind)).fetchone()
            if token:
                revoke(db, token["session_id"])
