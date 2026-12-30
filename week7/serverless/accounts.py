"""Project authorization and rotating sessions backed by DynamoDB."""

import hmac
import secrets
import time
from uuid import uuid4

from fastapi import HTTPException

from week7.auth import _password_digest
from week7.sessions import ACCESS_SECONDS, LOGIN_LIMIT, LOGIN_SECONDS, REFRESH_SECONDS, SESSION_SECONDS, digest

from .ddb import Conflict


def now():
    return int(time.time())


def principal(db, actor):
    account = db.get("USER#" + actor)
    if not account or not account["active"]:
        raise HTTPException(403, "Account unavailable.")
    return account


def authorize(db, actor, project, hidden=False):
    account = principal(db, actor)
    membership = db.get(account["pk"], "PROJECT#" + project)
    if not membership:
        raise HTTPException(404 if hidden else 403, "Unavailable project or record.")
    return account, membership


def memberships(db, actor):
    principal(db, actor)
    return [{"project_id": row["project_id"], "role": row["role"]}
            for row in db.query("USER#" + actor, "PROJECT#")]


def invite(db, actor, password, project, role, *, seed=False):
    pk = "USER#" + actor
    if not 16 <= len(password) <= 256 or not password.isascii() or not password.isprintable():
        raise ValueError("Use a printable password of 16 to 256 characters.")
    if role not in {"member", "pm"}:
        raise ValueError("Invalid project role.")
    old = db.get(pk)
    if seed and old:
        if not old["active"] or hmac.compare_digest(_password_digest(password, bytes.fromhex(old["salt"])),
                                                    bytes.fromhex(old["password"])):
            return
    salt = secrets.token_bytes(16)
    details = {"active": True, "salt": salt.hex(), "password": _password_digest(password, salt).hex(),
               "credentials": uuid4().hex}
    previous_role = db.get(pk, "PROJECT#" + project)
    db.transact(db.put(pk, "META", details, old),
                db.put(pk, "PROJECT#" + project, {"project_id": project, "role": role}, previous_role))


def disable(db, actor):
    account = principal(db, actor)
    db.replace(account["pk"], "META", {**account, "active": False, "credentials": uuid4().hex}, account)


def token_key(value, kind):
    return "TOKEN#" + kind + "#" + digest(value).hex()


def mint(db, family):
    access, refresh = (secrets.token_urlsafe(32) for _ in range(2))
    current = now()
    writes = []
    for kind, token, span in (("access", access, ACCESS_SECONDS), ("refresh", refresh, REFRESH_SECONDS)):
        expires = min(current + span, family["expires"])
        # Keep used refresh keys through the maximum family lifetime for replay detection.
        writes.append(db.put(token_key(token, kind), "META", {
            "family": family["pk"], "expires": expires, "ttl": family["expires"] if kind == "refresh" else expires,
        }))
    return (access, refresh), writes


def login(db, actor, password):
    rate = "LOGIN#" + digest(actor).hex()
    current = now()
    for _ in range(6):
        old = db.get(rate)
        active = old and old["ttl"] > current
        attempts = old["attempts"] if active else 0
        if attempts >= LOGIN_LIMIT:
            raise HTTPException(429, "Too many sign-in attempts. Try again later.",
                                headers={"Retry-After": str(LOGIN_SECONDS)})
        try:
            db.replace(rate, "META", {"attempts": attempts + 1,
                                      "ttl": old["ttl"] if active else current + LOGIN_SECONDS}, old)
            break
        except Conflict:
            continue
    else:
        raise HTTPException(429, "Too many simultaneous sign-in attempts.")
    account = db.get("USER#" + actor)
    salt = bytes.fromhex(account["salt"]) if account else bytes(16)
    expected = bytes.fromhex(account["password"]) if account else bytes(64)
    if not hmac.compare_digest(_password_digest(password, salt), expected) or not account or not account["active"]:
        raise HTTPException(401, "Invalid username or password.")
    family = {"pk": "SESSION#" + uuid4().hex, "actor": actor, "credentials": account["credentials"],
              "expires": current + SESSION_SECONDS, "ttl": current + SESSION_SECONDS, "revoked": False}
    tokens, writes = mint(db, family)
    rate_row = db.get(rate)
    db.transact(db.put(family["pk"], "META", family), db.guard(account), *writes,
                *([db.delete(rate_row)] if rate_row else []))
    return tokens


def lookup(db, value, kind):
    if not value or len(value) != 43:
        return None, None
    token = db.get(token_key(value, kind))
    return (token, db.get(token["family"])) if token else (None, None)


def valid_family(db, family):
    if not family or family["revoked"] or family["expires"] <= now():
        return None
    account = db.get("USER#" + family["actor"])
    if account and account["active"] and account["credentials"] == family["credentials"]:
        return account
    return None


def access_actor(db, value):
    token, family = lookup(db, value, "access")
    if token and token["expires"] > now() and valid_family(db, family):
        return family["actor"]
    return None


def revoke(db, family):
    for _ in range(6):
        if not family or family["revoked"]:
            return
        try:
            db.replace(family["pk"], "META", {**family, "revoked": True}, family)
            return
        except Conflict:
            family = db.get(family["pk"])
    raise Conflict("Could not revoke a busy session")


def refresh(db, value):
    for _ in range(6):
        token, family = lookup(db, value, "refresh")
        account = valid_family(db, family)
        if not token or not account:
            return None
        if token.get("used"):
            revoke(db, family)
            return None
        if token["expires"] <= now():
            return None
        tokens, writes = mint(db, family)
        try:
            db.transact(db.guard(account), db.guard(family),
                        db.put(token["pk"], "META", {**token, "used": True}, token), *writes)
            return tokens
        except Conflict:
            continue
    raise Conflict("Could not refresh a busy session")


def logout(db, cookie, access):
    _, family = lookup(db, cookie, "refresh")
    if not family:
        _, family = lookup(db, access, "access")
    revoke(db, family)
