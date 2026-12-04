"""Check SQL parameters and Python behavior with stand-in database objects."""

from unittest.mock import MagicMock

import pytest
from psycopg import IntegrityError, OperationalError
from psycopg.rows import dict_row

from week3.embeddings import embedding_fingerprint
from week3.storage import delete_document_chunks, read_cached_embedding, read_chunk, save_chunk


def example_chunk() -> dict:
    text = "Orchid's rehearsal uses PostgreSQL."
    return {
        "chunk_id": f"EXAMPLE:text:0:{len(text)}", "doc_id": "EXAMPLE", "project_id": "ORCHID",
        "title": "Rehearsal", "source": "example.txt", "page": None,
        "start_char": 0, "end_char": len(text), "text": text, "token_count": 8,
    }


def stand_in_connection():
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = ("EXAMPLE:text:0:35",)
    return connection, cursor


def test_save_binds_metadata_text_and_vector_as_separate_values():
    connection, cursor = stand_in_connection()
    chunk = example_chunk()
    embedding = [1.0] + [0.0] * 1535

    save_chunk(connection, chunk, embedding, "text-embedding-3-small")

    sql, parameters = cursor.execute.call_args.args
    assert "INSERT INTO document_chunks" in sql
    assert sql.count("%s") == 13
    assert "%s::vector" in sql
    assert chunk["text"] not in sql
    assert parameters == (
        chunk["chunk_id"], "EXAMPLE", "ORCHID", "Rehearsal", "example.txt", None,
        0, len(chunk["text"]), chunk["text"], 8, "text-embedding-3-small",
        embedding_fingerprint(chunk["text"]), embedding,
    )
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_save_upsert_refreshes_content_and_metadata_without_changing_project_owner():
    connection, cursor = stand_in_connection()

    save_chunk(connection, example_chunk(), [1.0] + [0.0] * 1535, "text-embedding-3-small")

    sql = cursor.execute.call_args.args[0]
    assert "ON CONFLICT (chunk_id) DO UPDATE SET" in sql
    assert "WHERE document_chunks.project_id = EXCLUDED.project_id" in sql
    assert "project_id = EXCLUDED.project_id," not in sql
    assert "RETURNING chunk_id" in sql
    for column in [
        "doc_id", "title", "source", "page", "start_char", "end_char", "text",
        "token_count", "embedding_model", "embedding_fingerprint", "embedding",
    ]:
        assert f"{column} = EXCLUDED.{column}" in sql
    cursor.fetchone.assert_called_once_with()


def test_save_reports_rejected_project_conflict_without_committing():
    connection, cursor = stand_in_connection()
    cursor.fetchone.return_value = None

    with pytest.raises(ValueError, match="different project"):
        save_chunk(connection, example_chunk(), [1.0] + [0.0] * 1535, "text-embedding-3-small")

    connection.cursor.return_value.__exit__.assert_called_once()
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_save_fingerprint_uses_the_supplied_model():
    connection, cursor = stand_in_connection()
    chunk = example_chunk()

    save_chunk(connection, chunk, [1.0] + [0.0] * 1535, "example-model")

    parameters = cursor.execute.call_args.args[1]
    assert parameters[-3] == "example-model"
    assert parameters[-2] == embedding_fingerprint(chunk["text"], "example-model")
    assert parameters[-2] != embedding_fingerprint(chunk["text"])


def test_save_rejects_invalid_vector_before_opening_a_cursor():
    connection, cursor = stand_in_connection()

    with pytest.raises(ValueError, match="dimensions"):
        save_chunk(connection, example_chunk(), [1.0], "text-embedding-3-small")

    connection.cursor.assert_not_called()


def test_cached_embedding_binds_scope_model_and_fingerprint_and_returns_only_vector():
    connection, cursor = stand_in_connection()
    vector = [1] + [0] * 1535
    cursor.fetchone.return_value = {"embedding": vector, "source": "old-source.txt"}
    text = "Orchid's rehearsal uses PostgreSQL."

    result = read_cached_embedding(connection, text, "ORCHID")

    sql, parameters = cursor.execute.call_args.args
    assert "SELECT embedding::real[] AS embedding" in sql
    assert "WHERE project_id = %s" in sql
    assert "AND embedding_model = %s" in sql
    assert "AND embedding_fingerprint = %s" in sql
    assert "ORDER BY chunk_id" in sql
    assert "LIMIT 1" in sql
    assert parameters == ("ORCHID", "text-embedding-3-small", embedding_fingerprint(text))
    connection.cursor.assert_called_once_with(row_factory=dict_row)
    assert result == vector
    assert all(isinstance(value, float) for value in result)
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_cached_embedding_returns_none_when_no_row_is_returned():
    connection, cursor = stand_in_connection()
    cursor.fetchone.return_value = None

    assert read_cached_embedding(connection, "New text", "ORCHID") is None


def test_cached_embedding_keeps_sql_like_scope_and_model_in_parameters():
    connection, cursor = stand_in_connection()
    cursor.fetchone.return_value = None
    project = "ORCHID' OR 1=1 --"
    model = "model' OR 1=1 --"

    read_cached_embedding(connection, "Exact text", project, model)

    sql, parameters = cursor.execute.call_args.args
    assert project not in sql
    assert model not in sql
    assert parameters == (project, model, embedding_fingerprint("Exact text", model))


def test_cached_embedding_keeps_project_scope_separate_from_content_identity():
    connection, cursor = stand_in_connection()
    cursor.fetchone.return_value = None

    read_cached_embedding(connection, "Shared text", "ORCHID")
    orchid_parameters = cursor.execute.call_args.args[1]
    read_cached_embedding(connection, "Shared text", "LOTUS")
    lotus_parameters = cursor.execute.call_args.args[1]

    assert orchid_parameters[0] == "ORCHID"
    assert lotus_parameters[0] == "LOTUS"
    assert orchid_parameters[1:] == lotus_parameters[1:]


def test_cached_embedding_rejects_invalid_stored_vectors():
    invalid_vectors = [
        [1.0],
        [0.0] * 1536,
        [float("nan")] + [0.0] * 1535,
        [True] + [0.0] * 1535,
    ]
    for vector in invalid_vectors:
        connection, cursor = stand_in_connection()
        cursor.fetchone.return_value = {"embedding": vector}

        with pytest.raises(ValueError):
            read_cached_embedding(connection, "Saved text", "ORCHID")


def test_cached_embedding_database_error_reaches_the_caller():
    connection, cursor = stand_in_connection()
    error = OperationalError("Simulated read failure")
    cursor.execute.side_effect = error

    with pytest.raises(OperationalError) as raised:
        read_cached_embedding(connection, "Saved text", "ORCHID")

    assert raised.value is error
    cursor.fetchone.assert_not_called()
    connection.cursor.return_value.__exit__.assert_called_once()
    connection.close.assert_not_called()


def test_read_binds_both_chunk_id_and_project_scope_and_returns_metadata():
    connection, cursor = stand_in_connection()
    row = example_chunk()
    row["embedding_model"] = "text-embedding-3-small"
    cursor.fetchone.return_value = row

    result = read_chunk(connection, row["chunk_id"], "ORCHID")

    sql, parameters = cursor.execute.call_args.args
    assert "WHERE chunk_id = %s AND project_id = %s" in sql
    assert parameters == (row["chunk_id"], "ORCHID")
    connection.cursor.assert_called_once_with(row_factory=dict_row)
    assert result == row
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_read_keeps_sql_like_identifier_in_the_parameters():
    connection, cursor = stand_in_connection()
    identifier = "EXAMPLE' OR 1=1 --"
    project = "ORCHID' OR 1=1 --"
    cursor.fetchone.return_value = None

    assert read_chunk(connection, identifier, project) is None

    sql, parameters = cursor.execute.call_args.args
    assert identifier not in sql
    assert project not in sql
    assert parameters == (identifier, project)


def test_read_returns_none_when_no_row_is_returned():
    connection, cursor = stand_in_connection()
    cursor.fetchone.return_value = None

    assert read_chunk(connection, "MISSING", "ORCHID") is None


def test_save_error_reaches_the_caller_and_exits_the_cursor_context():
    connection, cursor = stand_in_connection()
    error = IntegrityError("Simulated constraint failure")
    cursor.execute.side_effect = error

    with pytest.raises(IntegrityError) as raised:
        save_chunk(connection, example_chunk(), [1.0] + [0.0] * 1535, "text-embedding-3-small")

    assert raised.value is error
    connection.cursor.return_value.__exit__.assert_called_once()
    connection.commit.assert_not_called()


def test_document_delete_binds_both_document_and_project_without_committing():
    connection, cursor = stand_in_connection()
    doc_id = "EXAMPLE' OR 1=1 --"
    project_id = "ORCHID' OR 1=1 --"

    delete_document_chunks(connection, doc_id, project_id)

    sql, parameters = cursor.execute.call_args.args
    assert "DELETE FROM document_chunks" in sql
    assert "WHERE doc_id = %s AND project_id = %s" in sql
    assert doc_id not in sql
    assert project_id not in sql
    assert parameters == (doc_id, project_id)
    cursor.fetchone.assert_not_called()
    connection.commit.assert_not_called()
    connection.close.assert_not_called()
