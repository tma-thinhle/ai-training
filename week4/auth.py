"""Bearer token rules, trusted token lookup and project permission checks."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
import re

from psycopg import Connection
from psycopg.rows import dict_row

TOKEN_BYTES = 32
TOKEN_LIFETIME_HOURS = 6
# token_urlsafe(32) encodes 32 random bytes as 43 URL-safe characters.
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
TOKEN_HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


class InvalidTokenError(ValueError):
    """The presented credential must not authenticate a caller."""


@dataclass(frozen=True)
class TokenRecord:
    """Trusted stored data, never fields accepted from the request body."""

    user_id: str
    token_hash: str
    expires_at: datetime
    revoked_at: datetime | None = None


def generate_token() -> str:
    """Return a new secret; its future issuer must deliver it privately once."""
    return token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """Fingerprint our random-token format, not human-chosen passwords."""
    if not isinstance(token, str) or TOKEN_PATTERN.fullmatch(token) is None:
        raise InvalidTokenError("Invalid or inactive token.")
    return sha256(token.encode("ascii")).hexdigest()


def verify_token(token: str, record: TokenRecord | None, now: datetime) -> str:
    """Return the stored user ID only for a matching, unexpired, unrevoked token.

    The caller will look up record by hash from trusted storage. This function
    grants no project access and does not establish whether the user is enabled.
    Passing time explicitly makes expiry tests independent of the wall clock.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Verification time must include a timezone.")
    presented_hash = hash_token(token)
    if record is None:
        raise InvalidTokenError("Invalid or inactive token.")
    if (not isinstance(record.user_id, str) or not record.user_id.strip()
            or not isinstance(record.token_hash, str)
            or TOKEN_HASH_PATTERN.fullmatch(record.token_hash) is None
            or not isinstance(record.expires_at, datetime)
            or record.expires_at.utcoffset() is None):
        raise ValueError("Stored token record is invalid.")
    if (not compare_digest(presented_hash, record.token_hash)
            or record.revoked_at is not None or now >= record.expires_at):
        raise InvalidTokenError("Invalid or inactive token.")
    return record.user_id


FIND_TOKEN_SQL = """
SELECT t.user_id, t.token_hash, t.expires_at, t.revoked_at, u.is_active
FROM week4.access_tokens AS t
JOIN week4.app_users AS u ON u.user_id = t.user_id
WHERE t.token_hash = %s
"""


def find_token_record(connection: Connection, token_hash: str) -> TokenRecord | None:
    """Return a token record only for an active user; perform no writes.

    Receives a hash, never the raw credential. The caller owns the connection and
    transaction. Expiry/revocation are still checked by auth.verify_token.
    Database errors propagate; unavailable storage is not a missing credential.
    """
    if not isinstance(token_hash, str) or TOKEN_HASH_PATTERN.fullmatch(token_hash) is None:
        raise ValueError("Token hash has invalid format.")
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(FIND_TOKEN_SQL, (token_hash,))
        row = cursor.fetchone()
    if row is None or row["is_active"] is not True:
        return None
    return TokenRecord(
        user_id=row["user_id"], token_hash=row["token_hash"],
        expires_at=row["expires_at"], revoked_at=row["revoked_at"],
    )


PROJECT_ACCESS_SQL = """
SELECT EXISTS (
    SELECT 1
    FROM week4.project_memberships AS m
    JOIN week4.app_users AS u ON u.user_id = m.user_id
    WHERE m.user_id = %s AND m.project_id = %s AND u.is_active
) AS allowed
"""


def require_project_access(connection: Connection, user_id: str, project_id: str) -> str:
    """Return the exact authorized project, or raise PermissionError.

    user_id must come from verified server-side authentication, not the request
    body or an identity header. Unknown projects and missing memberships have the
    same denial. This grants no write access, performs no writes and caches no
    decisions. The caller owns the supplied connection and transaction.
    """
    if (not isinstance(user_id, str) or not user_id.strip()
            or not isinstance(project_id, str) or not project_id.strip()):
        raise ValueError("User and project IDs must contain text.")
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(PROJECT_ACCESS_SQL, (user_id, project_id))
        row = cursor.fetchone()
    if not isinstance(row, dict) or not isinstance(row.get("allowed"), bool):
        raise ValueError("Project permission lookup returned invalid data.")
    if row["allowed"] is not True:
        raise PermissionError("Project access denied.")
    return project_id
