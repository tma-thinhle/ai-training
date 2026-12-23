"""Test snapshot/skip handling with mocked SQL results; no live isolation claim."""

from dataclasses import replace
from unittest.mock import MagicMock
from uuid import UUID

from psycopg import OperationalError
from psycopg.pq import TransactionStatus
import pytest

from week4.ingestion import storage
from week4.ingestion.chunking import chunk_text, chunking_hash
from week4.ingestion.documents import Document, hash_text


@pytest.fixture
def setup():
    body = "A\n\nB\n\n"
    document = Document("DOC-1", "ALPHA", "Plan", body, "documents.json", hash_text(body))
    row = {"doc_id": document.doc_id, "project_id": document.project_id,
           "title": document.title, "source": document.source, "body": body,
           "content_hash": document.content_hash, "version": 3, "chunking_hash": chunking_hash(2)}
    rows = [{"chunk_id": UUID(int=i + 1), "doc_id": "DOC-1", "position": c.position,
             "start_char": c.start_char, "end_char": c.end_char, "text": c.text,
             "text_hash": c.text_hash} for i, c in enumerate(chunk_text(body, 2))]
    connection = MagicMock()
    connection.info.transaction_status = TransactionStatus.IDLE
    connection.transaction.return_value.__exit__.return_value = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = row
    cursor.fetchall.return_value = rows
    return connection, cursor, row, rows, document


def read(connection):
    return storage.read_document_snapshot(connection, "DOC-1", "ALPHA")


def test_snapshot_keeps_document_version_and_occurrences_in_one_read_transaction(setup):
    connection, cursor, row, rows, document = setup
    snapshot = read(connection)
    assert snapshot.document == document and snapshot.version == 3
    assert [chunk.chunk_id for chunk in snapshot.chunks] == [UUID(int=1), UUID(int=2)]
    calls = cursor.execute.call_args_list
    assert calls[0].args == (storage.SET_SNAPSHOT_SQL,)
    assert calls[1].args[1] == calls[2].args[1] == ("DOC-1", "ALPHA")
    connection.transaction.return_value.__exit__.assert_called_once_with(None, None, None)
    connection.close.assert_not_called()
    connection.commit.assert_not_called()


def test_missing_document_returns_none_without_fetching_chunks(setup):
    connection, cursor, row, rows, document = setup
    cursor.fetchone.side_effect = [None, None]
    assert read(connection) is None
    cursor.fetchall.assert_not_called()


def test_foreign_id_is_denied_without_fetching_its_body_or_chunks(setup):
    connection, cursor, row, rows, document = setup
    cursor.fetchone.side_effect = [None, {"present": 1}]
    with pytest.raises(PermissionError):
        read(connection)
    assert cursor.execute.call_args_list[-1].args == (storage.DOCUMENT_ID_EXISTS_SQL, ("DOC-1",))
    cursor.fetchall.assert_not_called()


def test_unexpected_foreign_document_row_is_not_returned(setup):
    connection, cursor, row, rows, document = setup
    row["project_id"] = "BETA"
    with pytest.raises(PermissionError):
        read(connection)
    cursor.fetchall.assert_not_called()


def test_active_connection_is_rejected_before_a_new_snapshot(setup):
    connection, cursor, row, rows, document = setup
    connection.info.transaction_status = TransactionStatus.INTRANS
    with pytest.raises(ValueError, match="idle connection"):
        read(connection)
    connection.transaction.assert_not_called()


@pytest.mark.parametrize("failure", ["body_hash", "version", "title"])
def test_invalid_stored_document_cannot_be_used_for_skipping(setup, failure):
    connection, cursor, row, rows, document = setup
    row[{"body_hash": "content_hash", "version": "version", "title": "title"}[failure]] = {
        "body_hash": "wrong", "version": 0, "title": " "}[failure]
    with pytest.raises(ValueError, match="Stored document"):
        read(connection)
    cursor.fetchall.assert_not_called()


@pytest.mark.parametrize("failure", ["missing", "text", "range", "position", "id", "doc"])
def test_invalid_stored_chunks_cannot_make_an_update_look_unchanged(setup, failure):
    connection, cursor, row, rows, document = setup
    if failure == "missing":
        rows.pop()
    elif failure == "text":
        rows[0]["text"] = "changed"
    elif failure == "range":
        rows[0]["end_char"] = 999
    elif failure == "position":
        rows[1]["position"] = 5
    elif failure == "id":
        rows[1]["chunk_id"] = rows[0]["chunk_id"]
    else:
        rows[0]["doc_id"] = "OTHER"
    with pytest.raises(ValueError):
        read(connection)


def test_storage_failure_is_not_treated_as_a_missing_document(setup):
    connection, cursor, row, rows, document = setup
    cursor.fetchone.side_effect = OperationalError("Unavailable")
    with pytest.raises(OperationalError):
        read(connection)


def test_read_transaction_exit_failure_prevents_a_successful_snapshot(setup):
    connection, cursor, row, rows, document = setup
    connection.transaction.return_value.__exit__.side_effect = OperationalError("Read finish failed")
    with pytest.raises(OperationalError):
        read(connection)


def test_unchanged_input_is_recognized_without_additional_queries(setup):
    connection, cursor, row, rows, document = setup
    snapshot = read(connection)
    query_count = cursor.execute.call_count
    assert storage.document_unchanged(document, snapshot, max_tokens=2)
    assert cursor.execute.call_count == query_count


@pytest.mark.parametrize("change", ["body", "title", "source", "settings"])
def test_body_metadata_or_settings_changes_are_not_skipped(setup, change):
    connection, cursor, row, rows, document = setup
    snapshot = read(connection)
    limit = 2
    if change == "body":
        document = replace(document, body="Changed", content_hash=hash_text("Changed"))
    elif change == "title":
        document = replace(document, title="Renamed plan")
    elif change == "source":
        document = replace(document, source="other.json")
    else:
        limit = 3
    assert not storage.document_unchanged(document, snapshot, max_tokens=limit)


def test_new_document_is_not_skipped(setup):
    document = setup[-1]
    assert not storage.document_unchanged(document, None, max_tokens=2)


@pytest.mark.parametrize("field", ["doc_id", "project_id"])
def test_wrong_snapshot_cannot_skip_another_document(setup, field):
    connection, cursor, row, rows, document = setup
    snapshot = read(connection)
    with pytest.raises(ValueError, match="different documents"):
        storage.document_unchanged(replace(document, **{field: "OTHER"}), snapshot, 2)


def test_invalid_incoming_hash_is_not_skipped(setup):
    connection, cursor, row, rows, document = setup
    with pytest.raises(ValueError, match="hash"):
        storage.document_unchanged(replace(document, content_hash="wrong"), read(connection), 2)
