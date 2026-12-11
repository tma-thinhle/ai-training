"""Verify the common cutoff/answer path, including errors and source boundaries."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from week3 import api, evaluate, experiment, rag, run, search, verify
from week3.tests.test_search_api import configure_api, example_row
from week3.tests.test_search import stand_in_connection


def model_client(decision="answer", citations=None):
    client = MagicMock()
    client.__enter__.return_value = client
    client.responses.create.return_value = SimpleNamespace(
        status="completed", model=rag.MODEL,
        output_text=json.dumps({"decision": decision, "message": "Orchid uses PostgreSQL.",
                                "citations": [example_row()["chunk_id"]] if citations is None else citations}),
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
    )
    return client


def test_cutoff_retains_boundary_and_discards_more_distant_rows():
    close = {**example_row(), "distance": search.MAX_COSINE_DISTANCE}
    far = {**example_row(), "distance": search.MAX_COSINE_DISTANCE + 0.00001}
    connection, cursor = stand_in_connection([close, far])
    result = search.retrieve_context(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA")
    assert result["chunks"] == [close]
    assert result["candidates"] == [close, far]


def test_far_foreign_passage_fails_instead_of_being_hidden_by_cutoff():
    connection, cursor = stand_in_connection([{**example_row(), "project_id": "BETA", "distance": 0.99}])
    with pytest.raises(search.SearchScopeError):
        search.retrieve_context(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA")


@pytest.mark.parametrize("cutoff", [True, float("nan"), -1, 3])
def test_invalid_cutoff_stops_before_search(cutoff):
    connection, cursor = stand_in_connection()
    with pytest.raises(ValueError):
        search.retrieve_context(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA", cutoff)
    cursor.execute.assert_not_called()


def test_no_context_abstains_without_a_generation_request():
    client = Mock()
    result = rag.respond(client, "An unrelated question", {"chunks": []}, "")
    assert result["decision"] == "abstain"
    assert result["model_called"] is False
    assert result["reason"] == "distance_cutoff"
    client.responses.create.assert_not_called()


@pytest.mark.parametrize("decision", ["answer", "clarify", "abstain"])
def test_grounded_step_accepts_three_explicit_decisions_and_records_usage(decision):
    client = model_client(decision)
    stats = rag.new_stats()
    result = rag.respond(client, "Which database?", {"chunks": [example_row()]}, "2026-12-03T19:00:00Z", stats)
    assert result["decision"] == decision
    assert stats["requests"] == 1 and stats["input_tokens"] == 100
    request = client.responses.create.call_args.kwargs
    assert request["store"] is False
    payload = json.loads(request["input"][1]["content"])
    assert payload["passages"][0]["chunk_id"] == example_row()["chunk_id"]


@pytest.mark.parametrize("citations", [["invented"], [], [example_row()["chunk_id"]] * 2])
def test_answer_rejects_invented_missing_or_duplicate_citations(citations):
    with pytest.raises(ValueError, match="citations"):
        rag.respond(model_client(citations=citations), "Which database?", {"chunks": [example_row()]}, "")


def test_incomplete_or_invalid_output_is_an_error_not_an_abstention():
    client = model_client()
    client.responses.create.return_value.status = "incomplete"
    with pytest.raises(ValueError, match="did not complete"):
        rag.respond(client, "Which database?", {"chunks": [example_row()]}, "")
    client.responses.create.return_value.status = "completed"
    client.responses.create.return_value.output_text = "bad JSON"
    with pytest.raises(ValueError):
        rag.respond(client, "Which database?", {"chunks": [example_row()]}, "")


def test_api_ask_uses_cutoff_and_skips_answer_model_when_no_context(monkeypatch):
    http, provider, constructor, connection, cursor, connector = configure_api(monkeypatch, [{**example_row(), "distance": 0.95}])
    response = http.post("/ask", json={"project_id": "ALPHA", "question": "Where is Jupiter?"})
    assert response.status_code == 200
    assert response.json()["decision"] == "abstain"
    assert response.json()["chunks"] == response.json()["citations"] == []
    provider.responses.create.assert_not_called()


def test_api_ask_returns_validated_citations_and_rejects_cross_scope(monkeypatch):
    http, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    provider.responses.create.return_value = model_client().responses.create.return_value
    response = http.post("/ask", json={"project_id": "ALPHA", "question": "Which database?"})
    assert response.status_code == 200
    assert response.json()["decision"] == "answer"
    assert response.json()["citations"] == [example_row()["chunk_id"]]
    constructor.reset_mock()
    response = http.post("/ask", json={"project_id": "BETA", "question": "Which database?"})
    assert response.status_code == 403
    constructor.assert_not_called()


def test_comparison_delegates_to_the_main_pipeline(monkeypatch, tmp_path):
    pipeline = Mock(return_value={"status": "completed"})
    monkeypatch.setattr(run, "run_pipeline", pipeline)
    result = experiment.run_strategy([], [], "paragraph", tmp_path, 500, 75, tmp_path, tmp_path)
    assert result["status"] == "completed"
    pipeline.assert_called_once()


@pytest.mark.parametrize("response_failure", [False, True])
def test_main_evaluation_uses_shared_retrieval_and_answering_without_gold_in_prompt(monkeypatch, tmp_path, response_failure):
    chunk = example_row()
    case = {"query_id": "Q", "project_id": "ALPHA", "question": "Which database?",
            "expected_action": "answer", "expected_answer": "HIDDEN-GOLD", "relevant_doc_ids": ["EXAMPLE"],
            "required_evidence": [{"doc_id": "EXAMPLE", "source": "example.txt", "page": None,
                                   "start_char": 0, "end_char": len(chunk["text"]), "text": chunk["text"]}]}
    monkeypatch.setattr(verify, "verify_chunks", lambda chunks: {"matches_manifest": True})
    connection = MagicMock()
    monkeypatch.setattr(search, "connect_database", lambda: connection)
    monkeypatch.setattr(evaluate, "get_query_vector", lambda *args: [1.0] + [0.0] * 1535)
    contexts = [{"chunks": [chunk], "candidates": [chunk], "status": "context_found"}]
    contexts += [{"chunks": [], "candidates": [], "status": "no_relevant_context"}] * 3
    retriever = Mock(side_effect=contexts)
    monkeypatch.setattr(search, "retrieve_context", retriever)
    client = model_client()
    if response_failure:
        client.responses.create.side_effect = ValueError("Invalid response")
    monkeypatch.setattr(run, "create_client", lambda: client)
    report = run.evaluate_index([chunk], [case], tmp_path, tmp_path, "2026-12-03T19:00:00Z")
    assert report["summary"]["execution_checks_passed"] is (not response_failure)
    assert report["summary"]["retrieval_successful_queries"] == 4
    if response_failure:
        assert report["results"][0]["error_stage"] == "response"
        assert report["results"][0]["retrieval_status"] == "ok"
        assert report["results"][0]["recall_at_5"] == 1
    assert report["summary"]["unrelated_rejected_by_cutoff"] == 3
    assert report["summary"]["complete_evidence_hit_rate_at_1"] == 1
    assert retriever.call_count == 4
    assert client.responses.create.call_count == 1
    assert "HIDDEN-GOLD" not in json.dumps(client.responses.create.call_args.kwargs)
    assert (tmp_path / "retrieval.csv").is_file()


def test_index_failure_preserves_results_and_never_constructs_model_client(monkeypatch, tmp_path):
    monkeypatch.setattr(verify, "verify_chunks", lambda chunks: {"matches_manifest": False})
    constructor = Mock()
    monkeypatch.setattr(run, "create_client", constructor)
    case = {"query_id": "Q", "project_id": "ALPHA", "question": "Which database?", "relevant_doc_ids": ["EXAMPLE"]}
    report = run.evaluate_index([], [case], tmp_path, tmp_path, "")
    assert report["status"] == "failed"
    assert report["summary"]["failed_or_missing_queries"] == 4
    constructor.assert_not_called()


@pytest.mark.parametrize("dataset", run.DATASETS)
def test_dataset_selection_routes_to_one_pipeline(dataset, monkeypatch, tmp_path):
    loader = Mock(return_value=([], [], [], "2026-12-03T19:00:00Z"))
    pipeline = Mock(return_value={"status": "completed"})
    monkeypatch.setattr(run, "load_dataset", loader)
    monkeypatch.setattr(run, "run_pipeline", pipeline)
    assert run.main(["test", "--dataset", dataset, "--chunker", "paragraph", "--output", str(tmp_path / "run")]) == 0
    loader.assert_called_once_with(dataset)
    pipeline.assert_called_once()


def test_schema_command_does_not_silently_ignore_dataset_selection():
    with pytest.raises(SystemExit):
        run.main(["init-db", "--dataset", "long-documents"])
