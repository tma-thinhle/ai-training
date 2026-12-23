import psycopg
from psycopg.rows import dict_row

from .settings import ROOT, Settings


def connect(cfg: Settings):
    if not cfg.dsn:
        raise psycopg.OperationalError("Missing WEEK6_DATABASE_URL")
    return psycopg.connect(
        cfg.dsn,
        row_factory=dict_row,
        connect_timeout=3,
        options="-c search_path=week6,public -c statement_timeout=4000 -c timezone=UTC",
    )


def init(db):
    db.execute((ROOT / "schema.sql").read_text())
    db.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    db.execute("ALTER TABLE week6.chunks ADD COLUMN IF NOT EXISTS embedding vector(1536)")
