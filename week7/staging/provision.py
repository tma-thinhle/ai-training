"""Initialize hosted schema and grant the app a separate database identity."""

import os
import sys

import psycopg
from psycopg import sql

from week7.auth import set_password
from week7.db import connect, init
from week7.release_fixture import PROJECT, REQUESTER, REVIEWER
from week7.setup import seed
from week7.settings import settings

ROLE = "week7_runtime"


def provision(cfg, password, requester, reviewer, *, rotate=False):
    with connect(cfg) as db:
        init(db)
        seed(db, demo_users=False)
        role = sql.Identifier(ROLE)
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (ROLE,)).fetchone():
            db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password)))
        elif rotate:
            db.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(role, sql.Literal(password)))
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA week7 TO {}").format(role))
        db.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA week7 TO {}").format(role))
        db.execute(sql.SQL("GRANT INSERT, UPDATE ON auth_sessions,auth_tokens,auth_attempts TO {}").format(role))
        db.execute(sql.SQL("GRANT DELETE ON auth_sessions,auth_attempts TO {}").format(role))
        db.execute(sql.SQL(
            "GRANT INSERT ON runs,reports,report_versions,review_events,send_receipts,"
            "report_jobs,report_job_events,model_reservations TO {}"
        ).format(role))
        db.execute(sql.SQL("GRANT UPDATE ON runs,reports,report_jobs,model_reservations TO {}").format(role))
        # PostgreSQL requires UPDATE permission on a column for row-level FOR SHARE locks.
        for table in ("users", "memberships", "account_passwords"):
            db.execute(sql.SQL("GRANT UPDATE (actor) ON {} TO {}").format(sql.Identifier(table), role))
        db.execute(sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA week7 TO {}").format(role))
        for actor, project_role, secret in ((REQUESTER, "member", requester), (REVIEWER, "pm", reviewer)):
            db.execute("INSERT INTO users(actor) VALUES(%s) ON CONFLICT DO NOTHING", (actor,))
            db.execute("INSERT INTO memberships VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                       (actor, PROJECT, project_role))
            if not db.execute("SELECT 1 FROM account_passwords WHERE actor=%s", (actor,)).fetchone():
                set_password(db, actor, secret)


def main():
    try:
        provision(
            settings(), os.environ["WEEK7_RUNTIME_PASSWORD"],
            os.environ["WEEK7_RELEASE_REQUESTER_PASSWORD"], os.environ["WEEK7_RELEASE_REVIEWER_PASSWORD"],
            rotate=sys.argv[1:] == ["rotate"],
        )
    except (psycopg.Error, ValueError, KeyError) as error:
        raise SystemExit(f"Staging database setup failed ({type(error).__name__}).") from None


if __name__ == "__main__":
    main()
