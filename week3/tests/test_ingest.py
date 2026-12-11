"""Check the one transactional ingestion path and its failure boundaries."""

import json
from contextlib import nullcontext
from unittest.mock import MagicMock, Mock

import pytest

from week3 import ingest, evaluate
from week3.embeddings import new_embedding_stats
from week3.tests.test_search_api import example_row


def vector():
    return [1.0] + [0.0] * 1535


def setup_ingestion(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(ingest, "connect_database", lambda: connection)
    monkeypatch.setattr(ingest, "create_client", lambda: nullcontext(Mock()))
    return connection


def test_exact_cached_chunk_does_not_request_another_vector(monkeypatch, tmp_path):
    embed = Mock(return_value=vector())
    monkeypatch.setattr(ingest, "embed_text", embed)
    stats = new_embedding_stats()
    assert ingest.chunk_vector(Mock(), example_row(), tmp_path, stats) == vector()
    assert ingest.chunk_vector(Mock(), example_row(), tmp_path, stats) == vector()
    assert embed.call_count == 1 and stats["reused_chunks"] == 1
    ingest.chunk_vector(Mock(), {**example_row(), "project_id": "BETA"}, tmp_path, stats)
    ingest.chunk_vector(Mock(), {**example_row(), "text": "Changed text."}, tmp_path, stats)
    assert embed.call_count == 3


def test_corrupt_cache_does_not_trigger_replacement_request(monkeypatch, tmp_path):
    chunk = example_row()
    path = evaluate.query_cache_path(tmp_path, chunk["text"], chunk["project_id"])
    path.parent.mkdir(parents=True)
    path.write_text("{}", encoding="utf-8")
    embed = Mock()
    monkeypatch.setattr(ingest, "embed_text", embed)
    with pytest.raises(ValueError):
        ingest.chunk_vector(Mock(), chunk, tmp_path, new_embedding_stats())
    embed.assert_not_called()


def test_vector_request_failure_does_not_persist_a_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "embed_text", Mock(side_effect=RuntimeError("private detail")))
    with pytest.raises(RuntimeError):
        ingest.chunk_vector(Mock(), example_row(), tmp_path, new_embedding_stats())
    assert list(tmp_path.rglob("*.json")) == []


def test_all_vectors_precede_replacement_and_report_records_commit(monkeypatch, tmp_path):
    setup_ingestion(monkeypatch)
    events = []
    chunks = [example_row(), {**example_row(), "chunk_id": "SECOND"}]
    def prepare(*args):
        events.append("vector")
        return vector()
    def replace(prepared, vectors):
        assert prepared == chunks and len(vectors) == 2
        events.append("replace")
        return {"committed": True, "removed_chunks": 7, "inserted_chunks": 2}
    monkeypatch.setattr(ingest, "chunk_vector", prepare)
    monkeypatch.setattr(ingest, "replace_active_index", replace)
    result = ingest.ingest_chunks(chunks, tmp_path, tmp_path / "cache")
    assert events == ["vector", "vector", "replace"]
    assert result["status"] == "completed" and result["replacement"]["committed"]


def test_database_preflight_failure_never_prepares_vectors(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "connect_database", Mock(side_effect=RuntimeError("private detail")))
    constructor, replace = Mock(), Mock()
    monkeypatch.setattr(ingest, "create_client", constructor)
    monkeypatch.setattr(ingest, "replace_active_index", replace)
    result = ingest.ingest_chunks([example_row()], tmp_path, tmp_path / "cache")
    assert result["status"] == "failed" and result["phase"] == "database_preflight"
    assert "private detail" not in (tmp_path / "ingestion.json").read_text()
    constructor.assert_not_called()
    replace.assert_not_called()


def test_interruption_preserves_report_without_replacing_index(monkeypatch, tmp_path):
    setup_ingestion(monkeypatch)
    monkeypatch.setattr(ingest, "chunk_vector", Mock(side_effect=KeyboardInterrupt()))
    replace = Mock()
    monkeypatch.setattr(ingest, "replace_active_index", replace)
    with pytest.raises(KeyboardInterrupt):
        ingest.ingest_chunks([example_row()], tmp_path, tmp_path / "cache")
    assert json.loads((tmp_path / "ingestion.json").read_text())["status"] == "interrupted"
    replace.assert_not_called()


def test_replacement_failure_reaches_transaction_context(monkeypatch):
    connection = setup_ingestion(monkeypatch)
    failure = RuntimeError("later save failed")
    save = Mock(side_effect=[None, failure])
    monkeypatch.setattr(ingest, "save_chunk", save)
    chunks = [example_row(), {**example_row(), "chunk_id": "SECOND"}]
    with pytest.raises(RuntimeError):
        ingest.replace_active_index(chunks, [vector(), vector()])
    assert save.call_count == 2
    assert connection.__exit__.call_args.args[:2] == (RuntimeError, failure)


def test_invalid_empty_or_incomplete_replacement_never_opens_database(monkeypatch):
    connector = Mock()
    monkeypatch.setattr(ingest, "connect_database", connector)
    for chunks, vectors in [([], []), ([example_row()], [])]:
        with pytest.raises(ValueError):
            ingest.replace_active_index(chunks, vectors)
    connector.assert_not_called()
