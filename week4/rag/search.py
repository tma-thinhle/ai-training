"""Authorized question-to-passage retrieval. No answer generation or live defaults."""

from dataclasses import dataclass
import json
from math import isfinite
from uuid import UUID

from openai import OpenAI
from psycopg import Connection
from psycopg.rows import dict_row

from week4 import auth
from week4.infra import costs, database, embeddings
from week4.ingestion.chunking import count_tokens
from week4.ingestion.documents import hash_text
from week4.infra.timing import measure

DEFAULT_TOP_K = 5
MAX_TOP_K = 20

SEARCH_SQL = """
SELECT d.doc_id, d.project_id, d.title, d.source, d.version AS document_version,
       c.chunk_id, c.position, c.start_char, c.end_char, c.text_hash, e.text,
       substring(d.body FROM c.start_char + 1 FOR c.end_char - c.start_char) = e.text
           AS source_matches,
       e.embedding <=> %s::vector AS distance
FROM week4.documents AS d
JOIN week4.document_chunks AS c ON c.doc_id = d.doc_id
JOIN week4.embeddings AS e ON e.text_hash = c.text_hash
WHERE d.project_id = %s
  AND EXISTS (
      SELECT 1 FROM week4.project_memberships AS m
      JOIN week4.app_users AS u ON u.user_id = m.user_id
      WHERE m.user_id = %s AND m.project_id = d.project_id AND u.is_active
  )
ORDER BY distance ASC, d.doc_id ASC, c.position ASC, c.chunk_id ASC
LIMIT %s
"""


@dataclass(frozen=True)
class SearchHit:
    doc_id: str
    project_id: str
    title: str
    source: str
    document_version: int
    chunk_id: UUID
    position: int
    start_char: int
    end_char: int
    text_hash: str
    text: str
    distance: float


@dataclass(frozen=True)
class RetrievalResult:
    question: str
    project_id: str
    hits: tuple[SearchHit, ...]
    embedding_input_tokens: int | None


def _validate_scope(user_id: str, project_id: str, top_k: int) -> None:
    if any(not isinstance(value, str) or not value.strip() for value in (user_id, project_id)):
        raise ValueError("User and project IDs must contain text.")
    if type(top_k) is not int or not 1 <= top_k <= MAX_TOP_K:
        raise ValueError("top_k must be an integer from 1 to 20.")


def _read_hit(row: dict, project_id: str) -> SearchHit:
    """Reject a malformed/foreign result rather than return partial evidence."""
    if row["project_id"] != project_id:
        raise PermissionError("Search returned evidence outside the requested project.")
    for name in ("doc_id", "title", "source", "text"):
        if not isinstance(row[name], str) or not row[name].strip():
            raise ValueError("Search returned invalid source metadata.")
    for name in ("document_version", "position", "start_char", "end_char"):
        if type(row[name]) is not int:
            raise ValueError("Search returned invalid source positions/version.")
    if (row["document_version"] < 1 or row["position"] < 0 or row["start_char"] < 0
            or row["end_char"] - row["start_char"] != len(row["text"])
            or row["source_matches"] is not True or hash_text(row["text"]) != row["text_hash"]):
        raise ValueError("Search evidence does not match its stored source.")
    distance = row["distance"]
    if (isinstance(distance, bool) or not isinstance(distance, (int, float))
            or not isfinite(distance) or not 0 <= distance <= 2):
        raise ValueError("Search returned an invalid cosine distance.")
    return SearchHit(
        doc_id=row["doc_id"], project_id=project_id, title=row["title"], source=row["source"],
        document_version=row["document_version"], chunk_id=UUID(str(row["chunk_id"])),
        position=row["position"], start_char=row["start_char"], end_char=row["end_char"],
        text_hash=row["text_hash"], text=row["text"], distance=float(distance))


def search_project(connection: Connection, *, user_id: str, project_id: str,
                   query_vector: list[float], top_k: int = DEFAULT_TOP_K) -> tuple[SearchHit, ...]:
    """Borrow a connection; read only authorized rows, with no provider calls.

    Identity must come from server-side authentication. Both an explicit permission
    check and the evidence SQL enforce membership; there is no global top-k step
    followed by Python filtering. Exact search is the baseline, without an ANN index.
    """
    _validate_scope(user_id, project_id, top_k)
    vector = embeddings.validate_vector(query_vector)
    auth.require_project_access(connection, user_id, project_id)
    params = (json.dumps(vector, allow_nan=False), project_id, user_id, top_k)
    with connection.cursor(row_factory=dict_row) as cursor:
        with measure("search_sql"):
            cursor.execute(SEARCH_SQL, params)
            rows = cursor.fetchall()
    if len(rows) > top_k:
        raise ValueError("Search returned more rows than requested.")
    hits = tuple(_read_hit(row, project_id) for row in rows)
    if len({hit.chunk_id for hit in hits}) != len(hits):
        raise ValueError("Search returned duplicate chunk occurrences.")
    if any(left.distance > right.distance for left, right in zip(hits, hits[1:])):
        raise ValueError("Search results are not ordered by distance.")
    return hits


def retrieve(question: str, *, user_id: str, project_id: str, client: OpenAI | None = None,
             max_input_tokens: int = 0, top_k: int = DEFAULT_TOP_K,
             cost_log: costs.CostLog | None = None, reference_id: str | None = None,
             search_query: str | None = None) -> RetrievalResult:
    """Check access, embed one question, then recheck access and retrieve evidence.

    No client is constructed here. The token limit defaults to zero; enabling it
    in code does not authorize spending. An attempted request may incur usage even
    if retrieval later fails. Database connections close before the provider call.
    """
    _validate_scope(user_id, project_id, top_k)
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must contain text.")
    if type(max_input_tokens) is not int or max_input_tokens < 0:
        raise ValueError("Question embedding limit must be a nonnegative integer.")
    query = question if search_query is None else search_query
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must contain text.")
    tokens = count_tokens(query)
    if tokens > embeddings.MAX_TEXT_TOKENS:
        raise ValueError("Question exceeds the embedding input limit.")
    with database.connect_database() as connection:
        connection.read_only = True
        auth.require_project_access(connection, user_id, project_id)
    # Check permissions before any provider work, including work that later fails.
    key = hash_text(query)
    with measure("embed"):
        batch = embeddings.create_missing_embeddings(
            client, {key: query}, max_texts=1, max_input_tokens=max_input_tokens,
            cost_log=cost_log, reference_id=reference_id, project_id=project_id)
    with database.connect_database() as connection:
        connection.read_only = True
        hits = search_project(connection, user_id=user_id, project_id=project_id,
                              query_vector=batch.vectors[key], top_k=top_k)
    return RetrievalResult(question, project_id, hits, batch.input_tokens)
