"""Run explicitly against local PostgreSQL/pgvector; each test uses a private schema."""

from math import sqrt
from uuid import uuid4

import pytest
from psycopg import errors, sql
from psycopg.rows import dict_row

from week3.documents import count_tokens
from week3.embeddings import EMBEDDING_MODEL
from week3.search import search_chunks
from week3.storage import (
    SCHEMA_PATH, connect_database, delete_document_chunks, read_cached_embedding, read_chunk, save_chunk,
)
from week3.verify import READ_INDEX_SQL, compare_index
from week3 import ingest


@pytest.fixture
def database():
    schema = "week3_test_" + uuid4().hex
    with connect_database() as setup:
        with setup.cursor() as cursor:
            cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            assert cursor.fetchone() is not None, "Initialize the vector extension first."
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(schema)))
            cursor.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        with connect_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
            yield connection, schema
    finally:
        with connect_database() as cleanup:
            with cleanup.cursor() as cursor:
                cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def example_chunk(doc_id="EXAMPLE", project="ALPHA", text="Orchid's Δ grows."):
    return {
        "chunk_id": f"{doc_id}:text:0:{len(text)}", "doc_id": doc_id, "project_id": project,
        "title": "Example", "source": "example.txt", "page": None, "start_char": 0,
        "end_char": len(text), "text": text, "token_count": count_tokens(text),
    }


def vector(first=1.0, second=0.0):
    return [first, second] + [0.0] * 1534


def test_unicode_round_trip_upsert_scope_and_array_conversion(database):
    connection, schema = database
    chunk = example_chunk()
    save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)
    chunk["title"] = "Updated title"
    save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)

    stored = read_chunk(connection, chunk["chunk_id"], "ALPHA")
    assert stored["text"] == chunk["text"]
    assert stored["page"] is None
    assert stored["title"] == "Updated title"
    assert read_cached_embedding(connection, chunk["text"], "ALPHA") == vector()
    assert read_cached_embedding(connection, chunk["text"], "BETA") is None
    foreign = chunk.copy()
    foreign["project_id"] = "BETA"
    with pytest.raises(ValueError, match="different project"):
        save_chunk(connection, foreign, vector(), EMBEDDING_MODEL)
    assert read_chunk(connection, chunk["chunk_id"], "ALPHA")["title"] == "Updated title"


def test_top_five_excludes_closer_foreign_vectors(database):
    connection, schema = database
    save_chunk(connection, example_chunk("FOREIGN", "BETA"), vector(), EMBEDDING_MODEL)
    for index in range(6):
        save_chunk(connection, example_chunk(f"ALPHA-{index}"), vector(1, index + 2), EMBEDDING_MODEL)
    for doc_id in ["AB-TIE", "AA-TIE"]:
        save_chunk(connection, example_chunk(doc_id), vector(1, 1), EMBEDDING_MODEL)

    rows = search_chunks(connection, vector(), "ALPHA", "ALPHA")

    assert [row["doc_id"] for row in rows] == ["AA-TIE", "AB-TIE", "ALPHA-0", "ALPHA-1", "ALPHA-2"]
    assert rows[0]["distance"] == pytest.approx(1 - 1 / sqrt(2))
    assert all(row["project_id"] == "ALPHA" for row in rows)


def test_mixed_model_rows_fail_instead_of_silently_entering_context(database):
    connection, schema = database
    save_chunk(connection, example_chunk("OTHER-MODEL"), vector(), "other-model")
    with pytest.raises(ValueError, match="incompatible embedding model"):
        search_chunks(connection, vector(), "ALPHA", "ALPHA")


def test_application_query_can_use_hnsw_and_both_indexes_exist(database):
    from week3.search import SEARCH_CHUNKS_SQL
    connection, schema = database
    for index in range(8):
        save_chunk(connection, example_chunk(f"INDEX-{index}"), vector(1, index + 1), EMBEDDING_MODEL)
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL enable_seqscan = off")
        cursor.execute("SET LOCAL enable_bitmapscan = off")
        cursor.execute("SET LOCAL enable_sort = off")
        cursor.execute("SET LOCAL jit = off")
        cursor.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + SEARCH_CHUNKS_SQL, (vector(), "ALPHA", 5))
        plan = cursor.fetchone()[0][0]
        cursor.execute("SELECT indexname FROM pg_indexes WHERE schemaname = %s", (schema,))
        names = {row[0] for row in cursor.fetchall()}
    from week3.experiment import plan_nodes
    assert {"idx_chunks_project", "idx_chunks_embedding"} <= names
    assert any(n.get("Index Name") == "idx_chunks_embedding" for n in plan_nodes(plan["Plan"]))


def test_database_enforces_range_page_length_and_token_constraints(database):
    connection, schema = database
    for field, value in [("start_char", 999), ("end_char", 999), ("page", 0), ("token_count", 0)]:
        chunk = example_chunk()
        chunk[field] = value
        with pytest.raises(errors.CheckViolation):
            with connection.transaction():
                save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)


def test_database_rejects_wrong_vector_dimensions_even_when_bypassing_python_validation(database):
    connection, schema = database
    chunk = example_chunk()
    save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)
    with pytest.raises(errors.DataException):
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute("UPDATE document_chunks SET embedding = %s::vector WHERE chunk_id = %s",
                               ([1.0], chunk["chunk_id"]))


def test_document_delete_and_replacement_roll_back_together(database):
    connection, schema = database
    original = example_chunk(text="Old.")
    replacement = example_chunk(text="Longer replacement.")
    other = example_chunk("OTHER", "BETA")
    save_chunk(connection, original, vector(), EMBEDDING_MODEL)
    save_chunk(connection, other, vector(), EMBEDDING_MODEL)
    with pytest.raises(RuntimeError):
        with connection.transaction():
            delete_document_chunks(connection, "EXAMPLE", "ALPHA")
            save_chunk(connection, replacement, vector(), EMBEDDING_MODEL)
            raise RuntimeError("Simulated later replacement failure")

    assert read_chunk(connection, original["chunk_id"], "ALPHA") is not None
    assert read_chunk(connection, replacement["chunk_id"], "ALPHA") is None
    assert read_chunk(connection, other["chunk_id"], "BETA") is not None
    delete_document_chunks(connection, "EXAMPLE", "ALPHA")
    save_chunk(connection, replacement, vector(), EMBEDDING_MODEL)
    assert read_chunk(connection, original["chunk_id"], "ALPHA") is None
    assert read_chunk(connection, other["chunk_id"], "BETA") is not None


def test_index_query_reports_dimensions_norm_and_detects_direct_zero_vector(database):
    connection, schema = database
    chunk = example_chunk()
    save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(READ_INDEX_SQL)
        rows = cursor.fetchall()
    expected = rows[0].copy()
    del expected["embedding_dimensions"]
    del expected["embedding_norm"]
    assert compare_index({chunk["chunk_id"]: expected}, rows)["matches_manifest"] is True
    with connection.cursor() as cursor:
        cursor.execute("UPDATE document_chunks SET embedding = %s::vector", ([0.0] * 1536,))
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(READ_INDEX_SQL)
        rows = cursor.fetchall()
    assert compare_index({chunk["chunk_id"]: expected}, rows)["matches_manifest"] is False


def test_connection_context_commit_and_rollback_are_visible_from_fresh_sessions(database):
    connection, schema = database
    chunk = example_chunk()
    save_chunk(connection, chunk, vector(), EMBEDDING_MODEL)
    connection.commit()
    with pytest.raises(RuntimeError):
        with connect_database() as writer:
            with writer.cursor() as cursor:
                cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(schema)))
            changed = chunk.copy()
            changed["title"] = "Must roll back"
            save_chunk(writer, changed, vector(), EMBEDDING_MODEL)
            raise RuntimeError("Simulated writer failure")
    with connect_database() as reader:
        with reader.cursor() as cursor:
            cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(schema)))
        assert read_chunk(reader, chunk["chunk_id"], "ALPHA")["title"] == "Example"


def test_whole_index_replacement_removes_old_rows_and_rolls_back_on_failure(database, monkeypatch):
    connection, schema = database
    original = example_chunk("OLD")
    save_chunk(connection, original, vector(), EMBEDDING_MODEL)
    connection.commit()

    def isolated_connection():
        opened = connect_database()
        with opened.cursor() as cursor:
            cursor.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
        return opened

    monkeypatch.setattr(ingest, "connect_database", isolated_connection)
    replacement = example_chunk("NEW")
    invalid = {**example_chunk("BROKEN"), "token_count": 0}
    with pytest.raises(errors.CheckViolation):
        ingest.replace_active_index([replacement, invalid], [vector(), vector()])
    assert read_chunk(connection, original["chunk_id"], "ALPHA") is not None
    assert read_chunk(connection, replacement["chunk_id"], "ALPHA") is None
    connection.rollback()
    result = ingest.replace_active_index([replacement], [vector()])
    assert result["removed_chunks"] == result["inserted_chunks"] == 1
    assert result["backup_created"] is False
    assert read_chunk(connection, original["chunk_id"], "ALPHA") is None
    assert read_chunk(connection, replacement["chunk_id"], "ALPHA") is not None
