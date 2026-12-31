import argparse
from getpass import getpass
import time
from datetime import date

import psycopg

from .auth import DEMO_USERS, set_password
from .db import connect, init
from .documents.corpus import load_documents
from .documents.ingest import ingest
from .settings import settings
from week7.release_fixture import PROJECT, REQUESTER, REVIEWER, seed_release_project


def seed(db, *, demo_users=True):
    documents = load_documents()
    for project in sorted({doc["project_id"] for doc in documents}):
        db.execute("INSERT INTO projects VALUES(%s) ON CONFLICT DO NOTHING", (project,))
    for actor, (project, role) in (DEMO_USERS.items() if demo_users else ()):
        db.execute("INSERT INTO users(actor) VALUES(%s) ON CONFLICT DO NOTHING", (actor,))
        db.execute("INSERT INTO projects VALUES(%s) ON CONFLICT DO NOTHING", (project,))
        db.execute(
            "INSERT INTO memberships VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (actor, project, role),
        )
    ingest(db, documents)
    if not demo_users:
        seed_release_project(db)


def index(cfg):
    from .provider import Provider

    provider = Provider(cfg, time.monotonic() + 100)
    with connect(cfg) as db:
        rows = db.execute(
            """SELECT chunk_id,excerpt,title FROM chunks JOIN documents USING(doc_id)
            WHERE approved AND effective <= %s AND embedding IS NULL""",
            (date.today(),),
        ).fetchall()
    if rows:
        vectors = provider.embed([row["title"] + "\n" + row["excerpt"] for row in rows])
        with connect(cfg) as db:
            for row, vector in zip(rows, vectors, strict=True):
                db.execute(
                    "UPDATE chunks SET embedding=%s::vector WHERE chunk_id=%s AND excerpt=%s",
                    (str(vector), row["chunk_id"], row["excerpt"]),
                )
        print(provider.usage)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "seed", "index"):
        commands.add_parser(name)
    invite = commands.add_parser("invite", help="Provision an account using trusted database access")
    invite.add_argument("actor")
    invite.add_argument("project")
    invite.add_argument("role", choices=["member", "pm"])
    invite.add_argument("--reactivate", action="store_true", help="Reactivate an explicitly disabled account")
    disable = commands.add_parser("disable", help="Disable an account and revoke its sessions")
    disable.add_argument("actor")
    args = parser.parse_args()
    command = args.command
    cfg = settings()
    if command == "index":
        return index(cfg)
    password = None
    if command == "invite":
        valid_name = 1 <= len(args.actor) <= 128 and args.actor.isascii() and args.actor.isprintable() and ":" not in args.actor
        if not cfg.accounts or args.actor in DEMO_USERS or not valid_name:
            parser.error("Use account mode and a distinct printable ASCII account name without a colon.")
        release_roles = {REQUESTER: "member", REVIEWER: "pm"}
        if args.project == PROJECT or args.actor in release_roles:
            if args.project != PROJECT or release_roles.get(args.actor) != args.role:
                parser.error("Release-check identities are restricted to their assigned release project roles.")
        password = getpass("New account password (leave blank to keep existing): ")
        if password and password != getpass("Confirm password: "):
            parser.error("Passwords did not match.")
    with connect(cfg) as db:
        if command == "init":
            return init(db)
        if command == "disable":
            actor = db.execute("UPDATE users SET active=false WHERE actor=%s RETURNING actor",
                               (args.actor,)).fetchone()
            if actor is None:
                parser.error("Account unavailable.")
            db.execute("UPDATE auth_sessions SET revoked_at=now() WHERE actor=%s AND revoked_at IS NULL",
                       (args.actor,))
        if command == "invite":
            db.execute("INSERT INTO users(actor) VALUES(%s) ON CONFLICT DO NOTHING", (args.actor,))
            if password:
                try:
                    set_password(db, args.actor, password)
                except ValueError as error:
                    parser.error(str(error))
            elif db.execute("SELECT 1 FROM account_passwords WHERE actor=%s", (args.actor,)).fetchone() is None:
                parser.error("A new account requires a password.")
            if args.reactivate:
                if not password:
                    parser.error("Reactivation requires a new password.")
                db.execute("UPDATE users SET active=true WHERE actor=%s", (args.actor,))
            db.execute(
                """INSERT INTO memberships(actor,project_id,role) VALUES(%s,%s,%s)
                ON CONFLICT(actor,project_id) DO UPDATE SET role=EXCLUDED.role""",
                (args.actor, args.project, args.role),
            )
        if command == "seed":
            seed(db, demo_users=not cfg.accounts)
    print({"invite": "Account membership saved.", "disable": "Account disabled.",
           "seed": "Training documents seeded."}[command])


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error as exc:
        raise SystemExit(
            f"Database setup failed ({exc.sqlstate}). Check WEEK7_DATABASE_URL, schema and extension permissions."
        ) from None
