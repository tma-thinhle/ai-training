"""Check index/source comparison and read-only verification with stand-ins."""

from unittest.mock import MagicMock, Mock

import pytest
from psycopg import OperationalError

from week3 import verify
from week3.ingest import load_manifest
from week3.documents import load_document, split_record


def expected_rows():
    expected = verify.expected_rows([c for entry in load_manifest() for record in load_document(entry) for c in split_record(record)])
    rows = []
    for wanted in expected.values():
        row = wanted.copy()
        row.update(embedding_dimensions=1536, embedding_norm=1.0)
        rows.append(row)
    return expected, rows


def test_all_current_chunks_match_with_truthful_fifteen_document_coverage():
    expected, rows = expected_rows()

    report = verify.compare_index(expected, rows)

    assert report["matches_manifest"] is True
    assert report["expected_documents"] == report["matching_documents"] == 15
    assert report["expected_chunks"] == report["stored_chunks"] == report["matching_chunks"] == 15
    assert all(doc["matching_chunks"] == doc["expected_chunks"] for doc in report["documents"])


def test_same_row_count_cannot_hide_a_missing_chunk_replaced_by_an_extra():
    expected, rows = expected_rows()
    missing = rows[0]["chunk_id"]
    rows[0] = rows[0].copy()
    rows[0]["chunk_id"] = "UNEXPECTED:example"

    report = verify.compare_index(expected, rows)

    assert report["stored_chunks"] == report["expected_chunks"]
    assert report["matches_manifest"] is False
    assert report["missing_chunk_ids"] == [missing]
    assert report["unexpected_chunk_ids"] == ["UNEXPECTED:example"]
    assert report["matching_documents"] == 14


def test_changed_text_metadata_scope_model_and_fingerprint_are_reported_by_field():
    for field, value in [
        ("text", "Private changed passage"), ("title", "Changed"), ("source", "changed.txt"),
        ("project_id", "BETA"), ("embedding_model", "other"), ("embedding_fingerprint", "old"),
        ("start_char", 3), ("page", 7), ("token_count", 1),
    ]:
        expected, rows = expected_rows()
        rows[0][field] = value
        report = verify.compare_index(expected, rows)
        assert report["matches_manifest"] is False
        assert field in report["mismatched_chunks"][0]["fields"]
        assert "Private changed passage" not in str(report)


def test_invalid_dimensions_and_zero_or_nonfinite_norms_fail_verification():
    for field, value in [("embedding_dimensions", 3), ("embedding_norm", 0),
                         ("embedding_norm", None), ("embedding_norm", float("nan")),
                         ("embedding_norm", float("inf")), ("embedding_norm", True)]:
        expected, rows = expected_rows()
        rows[0][field] = value
        report = verify.compare_index(expected, rows)
        assert report["matches_manifest"] is False
        assert field in report["mismatched_chunks"][0]["fields"]


def test_duplicate_backend_rows_do_not_collapse_into_a_successful_index():
    expected, rows = expected_rows()
    rows.append(rows[0].copy())

    report = verify.compare_index(expected, rows)

    assert report["matches_manifest"] is False
    assert report["duplicate_chunk_ids"] == [rows[0]["chunk_id"]]


def test_empty_database_reports_every_chunk_missing():
    expected, rows = expected_rows()
    report = verify.compare_index(expected, [])
    assert report["matches_manifest"] is False
    assert report["matching_documents"] == 0
    assert len(report["missing_chunk_ids"]) == 15


def test_verification_uses_read_only_snapshot_and_records_server_versions(monkeypatch):
    expected, rows = expected_rows()
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {"postgresql_version": "16.example", "pgvector_version": "example"}
    cursor.fetchall.return_value = rows
    monkeypatch.setattr(verify, "connect_database", Mock(return_value=connection))

    result = verify.verify_chunks([c for entry in load_manifest() for record in load_document(entry) for c in split_record(record)])

    calls = cursor.execute.call_args_list
    assert calls[0].args[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
    assert calls[1].args[0] == verify.READ_VERSIONS_SQL
    assert calls[2].args[0] == verify.READ_INDEX_SQL
    assert result["matches_manifest"] is True
    assert result["server_versions"] == cursor.fetchone.return_value
    assert len(result["prepared_chunks_fingerprint"]) == 64
    connection.__exit__.assert_called_once_with(None, None, None)


def test_verification_error_exits_connection_without_exposing_a_success(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    error = OperationalError("Simulated missing schema")
    cursor.execute.side_effect = error
    monkeypatch.setattr(verify, "connect_database", Mock(return_value=connection))

    with pytest.raises(OperationalError) as raised:
        verify.verify_chunks([c for entry in load_manifest() for record in load_document(entry) for c in split_record(record)])

    assert raised.value is error
    assert connection.__exit__.call_args.args[:2] == (OperationalError, error)


