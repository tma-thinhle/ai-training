"""Compare the stored index with current source chunks without changing database rows."""

import json
from hashlib import sha256
from math import isfinite

from psycopg.rows import dict_row

from week3.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embedding_fingerprint
from week3.storage import connect_database

READ_INDEX_SQL = """
SELECT chunk_id, doc_id, project_id, title, source, page,
       start_char, end_char, text, token_count, embedding_model, embedding_fingerprint,
       vector_dims(embedding) AS embedding_dimensions,
       vector_norm(embedding) AS embedding_norm
FROM document_chunks
ORDER BY chunk_id
"""

READ_VERSIONS_SQL = """
SELECT current_setting('server_version') AS postgresql_version,
       (SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector_version
"""


def corpus_fingerprint(plan: dict) -> str:
    return sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def compare_index(expected: dict[str, dict], rows: list[dict]) -> dict:
    stored = {}
    duplicates = []
    for row in rows:
        identifier = row["chunk_id"]
        if identifier in stored:
            duplicates.append(identifier)
        stored[identifier] = row
    missing = sorted(set(expected) - set(stored))
    unexpected = sorted(set(stored) - set(expected))
    mismatched = []
    matched = set()
    for identifier, wanted in expected.items():
        if identifier not in stored:
            continue
        actual = stored[identifier]
        fields = [field for field, value in wanted.items() if actual.get(field) != value]
        if actual.get("embedding_dimensions") != EMBEDDING_DIMENSIONS:
            fields.append("embedding_dimensions")
        norm = actual.get("embedding_norm")
        if isinstance(norm, bool) or not isinstance(norm, (int, float)) or not isfinite(norm) or norm <= 0:
            fields.append("embedding_norm")
        if fields:
            mismatched.append({"chunk_id": identifier, "fields": sorted(fields)})
        else:
            matched.add(identifier)
    documents = []
    groups = {}
    for identifier, row in expected.items():
        key = (row["project_id"], row["doc_id"])
        groups.setdefault(key, []).append(identifier)
    for (project, doc_id), identifiers in sorted(groups.items()):
        documents.append({
            "doc_id": doc_id, "project_id": project, "expected_chunks": len(identifiers),
            "matching_chunks": sum(identifier in matched for identifier in identifiers),
        })
    return {
        "matches_manifest": not (missing or unexpected or mismatched or duplicates),
        "expected_documents": len(documents),
        "matching_documents": sum(doc["matching_chunks"] == doc["expected_chunks"] for doc in documents),
        "expected_chunks": len(expected), "stored_chunks": len(rows), "matching_chunks": len(matched),
        "missing_chunk_ids": missing, "unexpected_chunk_ids": unexpected,
        "duplicate_chunk_ids": sorted(set(duplicates)), "mismatched_chunks": mismatched,
        "documents": documents,
    }


def expected_rows(chunks: list[dict]) -> dict[str, dict]:
    fields = ("chunk_id", "doc_id", "project_id", "title", "source", "page",
              "start_char", "end_char", "text", "token_count")
    expected = {}
    for chunk in chunks:
        row = {field: chunk[field] for field in fields}
        row.update(embedding_model=EMBEDDING_MODEL, embedding_fingerprint=embedding_fingerprint(chunk["text"]))
        if row["chunk_id"] in expected:
            raise ValueError("Prepared chunks contain duplicate IDs.")
        expected[row["chunk_id"]] = row
    if not expected:
        raise ValueError("Cannot replace the active corpus with no chunks.")
    return expected


def verify_chunks(chunks: list[dict]) -> dict:
    expected = expected_rows(chunks)
    with connect_database() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cursor.execute(READ_VERSIONS_SQL)
            versions = cursor.fetchone()
            cursor.execute(READ_INDEX_SQL)
            result = compare_index(expected, cursor.fetchall())
    result["server_versions"] = versions
    result["prepared_chunks_fingerprint"] = corpus_fingerprint(list(expected.values()))
    return result

