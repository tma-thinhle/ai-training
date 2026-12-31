"""Basic demo accounts: self-selected projects, password login and bearer sessions."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
import psycopg
from psycopg.rows import dict_row

from week4 import auth
from week4.infra import database

PASSWORD_HASHER = PasswordHasher()


class UserExistsError(ValueError):
    pass


class UnknownProjectError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


@dataclass(frozen=True)
class Session:
    user_id: str
    project_ids: tuple[str, ...]
    access_token: str = field(repr=False)
    expires_at: datetime


def hash_password(password: str) -> str:
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("Password must contain 8 to 128 characters.")
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not isinstance(password_hash, str) or not password_hash:
        return False
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _issue_session(cursor, user_id: str, project_ids: tuple[str, ...]) -> Session:
    token = auth.generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=auth.TOKEN_LIFETIME_HOURS)
    cursor.execute("""INSERT INTO week4.access_tokens (token_hash, user_id, expires_at)
                      VALUES (%s, %s, %s)""", (auth.hash_token(token), user_id, expires_at))
    return Session(user_id, project_ids, token, expires_at)


def signup(user_id: str, password: str, project_id: str) -> Session:
    """Create user, chosen existing-project membership and token in one transaction."""
    with database.connect_database() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT user_id FROM week4.app_users WHERE user_id = %s", (user_id,))
            if cursor.fetchone() is not None:
                raise UserExistsError("User ID already exists.")
            cursor.execute("SELECT project_id FROM week4.projects WHERE project_id = %s FOR KEY SHARE", (project_id,))
            if cursor.fetchone() is None:
                raise UnknownProjectError("Project does not exist.")
            password_hash = hash_password(password)
            try:
                cursor.execute("INSERT INTO week4.app_users (user_id, password_hash) VALUES (%s, %s)",
                               (user_id, password_hash))
            except psycopg.errors.UniqueViolation:
                # The ID may have been registered after the first existence check.
                raise UserExistsError("User ID already exists.") from None
            cursor.execute("INSERT INTO week4.project_memberships (user_id, project_id) VALUES (%s, %s)",
                           (user_id, project_id))
            session = _issue_session(cursor, user_id, (project_id,))
    return session  # Return the raw token only after the transaction commits.


def login(user_id: str, password: str) -> Session:
    with database.connect_database() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""SELECT user_id, password_hash, is_active FROM week4.app_users
                              WHERE user_id = %s FOR SHARE""", (user_id,))
            row = cursor.fetchone()
            if row is None or row["is_active"] is not True or not verify_password(password, row["password_hash"]):
                raise InvalidCredentialsError("Invalid user ID or password.")
            cursor.execute("SELECT project_id FROM week4.project_memberships WHERE user_id = %s ORDER BY project_id",
                           (row["user_id"],))
            projects = tuple(item["project_id"] for item in cursor.fetchall())
            session = _issue_session(cursor, row["user_id"], projects)
    return session


def logout(user_id: str, token: str) -> None:
    with database.connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""UPDATE week4.access_tokens SET revoked_at = CURRENT_TIMESTAMP
                              WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL""",
                           (auth.hash_token(token), user_id))


def list_projects() -> list[str]:
    """Self-service demo signup intentionally exposes the existing project choices."""
    with database.connect_database() as connection:
        connection.read_only = True
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT project_id FROM week4.projects ORDER BY project_id")
            return [row["project_id"] for row in cursor.fetchall()]
