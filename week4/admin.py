"""Trusted operator setup. Never called by API startup or project readers."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from uuid import uuid4

from week4.infra import database
from week4.auth import TOKEN_HASH_PATTERN, TOKEN_LIFETIME_HOURS, generate_token, hash_token

WEEK4_ROOT = Path(__file__).resolve().parent
DEMO_MEMBERSHIPS = (("linh", "ALPHA"), ("minh", "BETA"), ("hoa", "GAMMA"))


def initialize_database() -> None:
    """Apply initial tables only. pgvector must already be installed by the operator."""
    schema = database.SCHEMA_PATH.read_text(encoding="utf-8")
    with database.connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            if cursor.fetchone() != (True,):
                raise ValueError("Install the pgvector extension before initializing Week 4.")
            cursor.execute(schema)


def migrate_auth() -> None:
    """Apply the additive password column once; never reset accounts or documents."""
    migration = (database.SCHEMA_PATH.parent / "migrations/001_password_hash.sql").read_text(encoding="utf-8")
    with database.connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            cursor.execute("SET LOCAL statement_timeout = '10s'")
            cursor.execute(migration)


def seed_demo() -> None:
    """Explicitly grant three synthetic users one project each; no resets/reactivation."""
    _seed_memberships(DEMO_MEMBERSHIPS)


def seed_negative_tests() -> None:
    """Add isolated synthetic test actors/projects, without touching course memberships."""
    path = WEEK4_ROOT.parent / "data/week4/negative/cases.json"
    entries = json.loads(path.read_text(encoding="utf-8"))["memberships"]
    _seed_memberships(tuple((entry["user_id"], entry["project_id"]) for entry in entries))


def seed_long_tests() -> None:
    """Add only the isolated long-benchmark readers and projects; never reset data."""
    from week4.evaluation.long_data import load_suite
    entries = load_suite()["memberships"]
    _seed_memberships(tuple((entry["user_id"], entry["project_id"]) for entry in entries))


def _seed_memberships(memberships: tuple[tuple[str, str], ...]) -> None:
    with database.connect_database() as connection:
        with connection.cursor() as cursor:
            for user_id, project_id in memberships:
                cursor.execute("INSERT INTO week4.projects (project_id) VALUES (%s) ON CONFLICT DO NOTHING",
                               (project_id,))
                cursor.execute("INSERT INTO week4.app_users (user_id) VALUES (%s) ON CONFLICT DO NOTHING",
                               (user_id,))
                cursor.execute("""INSERT INTO week4.project_memberships (user_id, project_id)
                                  VALUES (%s, %s) ON CONFLICT DO NOTHING""", (user_id, project_id))


def issue_token(user_id: str, *, hours: int = TOKEN_LIFETIME_HOURS) -> dict:
    """Save the raw token only in an ignored local file; return nonsecret metadata.

    This folder is for a private single-user development machine. Git exclusion
    is not filesystem access control. Do not share/upload it or use a shared PC.
    A failed commit removes this command's own new file. No existing file is replaced.
    """
    if not isinstance(user_id, str) or not user_id.strip() or type(hours) is not int or not 1 <= hours <= 24:
        raise ValueError("Specify a user and a lifetime of 1–24 hours.")
    token = generate_token()
    token_hash = hash_token(token)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=hours)
    directory = WEEK4_ROOT / ".secrets"
    directory.mkdir(exist_ok=True, mode=0o700)
    path = directory / f"token-{uuid4().hex}.env"
    created = False
    try:
        with database.connect_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM week4.app_users WHERE user_id = %s AND is_active FOR SHARE",
                               (user_id,))
                if cursor.fetchone() is None:
                    raise ValueError("User is missing or inactive.")
                cursor.execute("""INSERT INTO week4.access_tokens (token_hash, user_id, expires_at)
                                  VALUES (%s, %s, %s)""", (token_hash, user_id, expires_at))
                with path.open("x", encoding="utf-8") as output:
                    created = True
                    path.chmod(0o600)
                    output.write(f"WEEK4_BEARER_TOKEN={token}\n")
        return {"user_id": user_id, "token_file": str(path), "token_hash": token_hash,
                "expires_at": expires_at.isoformat()}
    except Exception:
        if created:
            path.unlink(missing_ok=True)
        raise


def revoke_token(token_hash: str) -> bool:
    """Revoke by the nonsecret hash, without putting a raw token in shell history."""
    if not isinstance(token_hash, str) or TOKEN_HASH_PATTERN.fullmatch(token_hash) is None:
        raise ValueError("Specify a lowercase SHA-256 token hash.")
    with database.connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""UPDATE week4.access_tokens SET revoked_at = CURRENT_TIMESTAMP
                              WHERE token_hash = %s AND revoked_at IS NULL""", (token_hash,))
            return cursor.rowcount == 1
