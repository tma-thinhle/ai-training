"""Exercise failures through the current flow, retaining every evaluation case."""

import json
from unittest.mock import MagicMock, Mock

import pytest

from week3 import evaluate, ingest, run, search, verify
from week3.tests.test_search_api import example_row
from week3.tests.test_rag_flow import model_client


def case():
    return {"query_id": "Q", "project_id": "ALPHA", "question": "Which database?", "relevant_doc_ids": ["EXAMPLE"]}


def setup(monkeypatch):
    monkeypatch.setattr(verify, "verify_chunks", lambda chunks: {"matches_manifest": True})
    client = model_client()
    constructor = Mock(return_value=client)
    monkeypatch.setattr(run, "create_client", constructor)
    return client, constructor


def test_query_database_failure_never_requests_vectors_and_keeps_failed_rows(monkeypatch, tmp_path):
    client, constructor = setup(monkeypatch)
    monkeypatch.setattr(search, "connect_database", Mock(side_effect=RuntimeError("private detail")))
    vector = Mock()
    monkeypatch.setattr(evaluate, "get_query_vector", vector)
    report = run.evaluate_index([example_row()], [case()], tmp_path, tmp_path, "")
    assert report["status"] == "failed"
    assert len(report["results"]) == report["summary"]["failed_or_missing_queries"] == 4
    assert report["summary"]["mean_recall_at_5"] == 0
    assert "private detail" not in (tmp_path / "retrieval.json").read_text()
    vector.assert_not_called()
    client.responses.create.assert_not_called()


def test_generation_failure_is_operational_error_not_successful_abstention(monkeypatch, tmp_path):
    client, constructor = setup(monkeypatch)
    client.responses.create.side_effect = RuntimeError("private detail")
    monkeypatch.setattr(search, "connect_database", MagicMock())
    monkeypatch.setattr(evaluate, "get_query_vector", lambda *args: [1.0] + [0.0] * 1535)
    contexts = [{"chunks": [example_row()], "candidates": [example_row()], "status": "context_found"}]
    contexts += [{"chunks": [], "candidates": [], "status": "no_relevant_context"}] * 3
    monkeypatch.setattr(search, "retrieve_context", Mock(side_effect=contexts))
    report = run.evaluate_index([example_row()], [case()], tmp_path, tmp_path, "")
    assert report["status"] == "failed"
    assert report["results"][0]["status"] == "error"
    assert report["summary"]["failed_or_missing_queries"] == 1
    assert report["summary"]["unrelated_rejected_by_cutoff"] == 3
    assert "private detail" not in json.dumps(report)


def test_interrupted_evaluation_persists_all_rows_and_propagates(monkeypatch, tmp_path):
    client, constructor = setup(monkeypatch)
    monkeypatch.setattr(search, "connect_database", Mock(side_effect=KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        run.evaluate_index([example_row()], [case()], tmp_path, tmp_path, "")
    report = json.loads((tmp_path / "retrieval.json").read_text())
    assert report["status"] == "interrupted" and len(report["results"]) == 4
    assert (tmp_path / "retrieval.csv").exists()


def test_unwritable_destination_stops_before_chunking_or_ingestion(monkeypatch, tmp_path):
    destination = tmp_path / "blocked"
    destination.write_text("Existing file", encoding="utf-8")
    ingester = Mock()
    monkeypatch.setattr(ingest, "ingest_chunks", ingester)
    with pytest.raises(FileExistsError):
        run.run_pipeline([], [], "paragraph", destination)
    ingester.assert_not_called()
