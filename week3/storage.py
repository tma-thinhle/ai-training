"""Configure database sessions, initialize the schema, and store chunks."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import Connection
from psycopg.rows import dict_row

from week3.embeddings import (
    EMBEDDING_MODEL,
    embedding_fingerprint,
    validate_embedding,
)

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

SAVE_CHUNK_SQL = """
INSERT INTO document_chunks (
    chunk_id, doc_id, project_id, title, source, page,
    start_char, end_char, text, token_count, embedding_model,
    embedding_fingerprint, embedding
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
ON CONFLICT (chunk_id) DO UPDATE SET
    doc_id = EXCLUDED.doc_id,
    title = EXCLUDED.title,
    source = EXCLUDED.source,
    page = EXCLUDED.page,
    start_char = EXCLUDED.start_char,
    end_char = EXCLUDED.end_char,
    text = EXCLUDED.text,
    token_count = EXCLUDED.token_count,
    embedding_model = EXCLUDED.embedding_model,
    embedding_fingerprint = EXCLUDED.embedding_fingerprint,
    embedding = EXCLUDED.embedding
WHERE document_chunks.project_id = EXCLUDED.project_id
RETURNING chunk_id
"""

READ_CHUNK_SQL = """
SELECT chunk_id, doc_id, project_id, title, source, page,
       start_char, end_char, text, token_count, embedding_model
FROM document_chunks
WHERE chunk_id = %s AND project_id = %s
"""

READ_CACHED_EMBEDDING_SQL = """
SELECT embedding::real[] AS embedding
FROM document_chunks
WHERE project_id = %s
  AND embedding_model = %s
  AND embedding_fingerprint = %s
ORDER BY chunk_id
LIMIT 1
"""

DELETE_DOCUMENT_CHUNKS_SQL = """
DELETE FROM document_chunks
WHERE doc_id = %s AND project_id = %s
"""


class DatabaseConfigurationError(ValueError):
    """The database URL is missing from local configuration and the environment."""


def connect_database() -> Connection:
    """Open a connection for use in a with block."""
    load_dotenv(CONFIG_PATH, override=False)
    database_url = os.environ.get("DATABASE_URL")
    if database_url is None or not database_url.strip():
        raise DatabaseConfigurationError("DATABASE_URL is not configured.")
    return psycopg.connect(database_url.strip(), connect_timeout=5, autocommit=False)


def initialize_database() -> None:
    """Apply the schema in an existing database."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(schema_sql)


def save_chunk(connection: Connection, chunk: dict, embedding: list[float],
               embedding_model: str) -> None:
    """Insert or refresh a chunk without transferring it between projects."""
    vector = validate_embedding(embedding)
    fingerprint = embedding_fingerprint(chunk["text"], embedding_model)
    parameters = (
        chunk["chunk_id"], chunk["doc_id"], chunk["project_id"], chunk["title"],
        chunk["source"], chunk["page"], chunk["start_char"], chunk["end_char"],
        chunk["text"], chunk["token_count"], embedding_model, fingerprint, vector,
    )
    with connection.cursor() as cursor:
        cursor.execute(SAVE_CHUNK_SQL, parameters)
        if cursor.fetchone() is None:
            raise ValueError("Chunk ID belongs to a different project.")


def read_chunk(connection: Connection, chunk_id: str, project_id: str) -> dict | None:
    """Read metadata within a project scope already authorized by the caller."""
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(READ_CHUNK_SQL, (chunk_id, project_id))
        return cursor.fetchone()


def read_cached_embedding(connection: Connection, text: str, project_id: str,
                          embedding_model: str = EMBEDDING_MODEL) -> list[float] | None:
    """Read a reusable vector within a project scope already authorized by the caller."""
    fingerprint = embedding_fingerprint(text, embedding_model)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(READ_CACHED_EMBEDDING_SQL, (project_id, embedding_model, fingerprint))
        row = cursor.fetchone()
    if row is None:
        return None
    return validate_embedding(row["embedding"])


def delete_document_chunks(connection: Connection, doc_id: str, project_id: str) -> None:
    """Delete a document's chunks within a project already authorized by the caller."""
    with connection.cursor() as cursor:
        cursor.execute(DELETE_DOCUMENT_CHUNKS_SQL, (doc_id, project_id))
