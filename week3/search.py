"""Retrieve the nearest five chunks inside an already-authorized project."""

import os
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from psycopg import Connection
from psycopg.rows import dict_row

from week3.documents import count_tokens
from week3.embeddings import EMBEDDING_MODEL, embed_text, validate_embedding
from week3.storage import connect_database

PROJECTS = {"ALPHA", "BETA", "GAMMA"}
TOP_K = 5
# Frozen calibration-F1 choice from reports/retrieval-abstention/2026-12-03_081701_UTC/artifacts/results.json.
MAX_COSINE_DISTANCE = 0.6792535352285882
NO_CONTEXT_MESSAGE = "I don't have enough relevant information in the available documents to answer this question."
MAX_QUESTION_CHARACTERS = 4000
MAX_QUESTION_TOKENS = 512
CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env"

# Keep the inner ordering distance-only for HNSW; break ties after candidate selection.
SEARCH_CHUNKS_SQL = """
SELECT * FROM (
SELECT chunk_id, doc_id, project_id, title, source, page,
       start_char, end_char, text, token_count, embedding_model,
       embedding <=> %s::vector AS distance
FROM document_chunks
WHERE project_id = %s
ORDER BY distance ASC
LIMIT %s
) AS nearest
ORDER BY distance ASC, chunk_id ASC
"""


class SearchConfigurationError(ValueError):
    """Required search configuration is missing or invalid."""


class SearchScopeError(ValueError):
    """The retrieval backend returned a row outside the authorized project."""


def load_allowed_project() -> str:
    load_dotenv(CONFIG_PATH, override=False)
    project = os.environ.get("SEARCH_ALLOWED_PROJECT", "").strip()
    if project not in PROJECTS:
        raise SearchConfigurationError("SEARCH_ALLOWED_PROJECT must name a supported project.")
    return project


def require_project_access(project_id: str, allowed_project: str) -> None:
    if allowed_project not in PROJECTS:
        raise SearchConfigurationError("Allowed project is not configured.")
    if project_id not in PROJECTS:
        raise ValueError("Requested project is not supported.")
    if project_id != allowed_project:
        raise PermissionError("Project access denied.")


def validate_question(question: str) -> None:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must contain text.")
    if len(question) > MAX_QUESTION_CHARACTERS or count_tokens(question) > MAX_QUESTION_TOKENS:
        raise ValueError("Question exceeds the search input limit.")


def search_chunks(connection: Connection, query_vector: list[float], project_id: str,
                  allowed_project: str) -> list[dict]:
    require_project_access(project_id, allowed_project)
    vector = validate_embedding(query_vector)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
        cursor.execute(SEARCH_CHUNKS_SQL, (vector, allowed_project, TOP_K))
        rows = cursor.fetchall()
    if len(rows) > TOP_K:
        raise ValueError("Search returned too many chunks.")
    for row in rows:
        if row.get("project_id") != allowed_project:
            raise SearchScopeError("Search returned a chunk outside the authorized project.")
        if row.get("embedding_model") != EMBEDDING_MODEL:
            raise ValueError("Search returned an incompatible embedding model.")
        distance = row.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or not isfinite(distance):
            raise ValueError("Search returned an invalid distance.")
    return rows


def search_documents(client: OpenAI, question: str, project_id: str,
                     allowed_project: str, stats: dict | None = None) -> list[dict]:
    """Authorize before connecting/requesting a vector; preserve database rank order."""
    require_project_access(project_id, allowed_project)
    validate_question(question)
    try:
        connection = connect_database()
    except ValueError:
        raise SearchConfigurationError("Database connection is not configured.") from None
    with connection:
        vector = embed_text(client, question, stats)
        return retrieve_context(connection, vector, project_id, allowed_project)["chunks"]


def retrieve_context(connection: Connection, query_vector: list[float], project_id: str,
                     allowed_project: str, max_distance: float = MAX_COSINE_DISTANCE) -> dict:
    """Shared API/evaluation retrieval: authorize, rank, then discard distant chunks."""
    if isinstance(max_distance, bool) or not isinstance(max_distance, (int, float)) or not isfinite(max_distance) or not 0 <= max_distance <= 2:
        raise ValueError("Cosine-distance cutoff must be a finite number between zero and two.")
    candidates = search_chunks(connection, query_vector, project_id, allowed_project)
    chunks = [chunk for chunk in candidates if chunk["distance"] <= max_distance]
    return {
        "status": "context_found" if chunks else "no_relevant_context",
        "message": None if chunks else NO_CONTEXT_MESSAGE,
        "max_distance": max_distance, "candidates": candidates, "chunks": chunks,
    }
