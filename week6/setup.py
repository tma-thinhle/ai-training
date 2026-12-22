import argparse
import time
from datetime import date

import psycopg

from .auth import DEMO_USERS
from .db import connect, init
from .documents.corpus import load_documents
from .documents.ingest import ingest
from .settings import settings


def seed(db):
    for actor, (project, role) in DEMO_USERS.items():
        db.execute("INSERT INTO users(actor) VALUES(%s) ON CONFLICT DO NOTHING", (actor,))
        db.execute("INSERT INTO projects VALUES(%s) ON CONFLICT DO NOTHING", (project,))
        db.execute(
            "INSERT INTO memberships VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (actor, project, role),
        )
    ingest(db, load_documents())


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
    parser.add_argument("command", choices=["init", "seed", "index"])
    command = parser.parse_args().command
    cfg = settings()
    if command == "index":
        return index(cfg)
    with connect(cfg) as db:
        if command == "init":
            return init(db)
        seed(db)
    print("Demo users and documents seeded.")


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error as exc:
        raise SystemExit(
            f"Database setup failed ({exc.sqlstate}). Check WEEK6_DATABASE_URL, schema and extension permissions."
        ) from None
