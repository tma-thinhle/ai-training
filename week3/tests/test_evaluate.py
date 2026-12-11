"""Check retrieval metrics, complete-case accounting and separate permission probes."""

import json
from unittest.mock import Mock

import pytest
from psycopg import OperationalError

from week3 import evaluate, search
from week3.embeddings import new_embedding_stats
from week3.ingest import load_manifest


def example_case(expected=None):
    return {
        "query_id": "EXAMPLE", "project_id": "ALPHA", "question": "Which database is used?",
        "relevant_doc_ids": ["DOC-A", "DOC-B"] if expected is None else expected,
    }


def row(doc_id, project="ALPHA"):
    return {"chunk_id": f"{doc_id}:example", "doc_id": doc_id, "project_id": project}


def test_repeated_document_chunks_count_once_without_replacing_the_top_five():
    result = evaluate.score_query(example_case(), [row("DOC-A"), row("DOC-A"), row("C"), row("D"), row("E")])

    assert result["recall_at_5"] == 0.5
    assert result["hit_at_5"] == 1
    assert result["reciprocal_rank_at_5"] == 1
    assert result["retrieved_doc_ids"] == ["DOC-A", "C", "D", "E"]
    assert len(result["retrieved_chunks"]) == 5
    assert result["retrieved_chunks"][4]["rank"] == 5


def test_first_relevant_chunk_rank_is_distinct_from_recall():
    result = evaluate.score_query(example_case(), [row("OTHER"), row("DOC-B"), row("DOC-A")])

    assert result["recall_at_5"] == 1
    assert result["hit_at_5"] == 1
    assert result["reciprocal_rank_at_5"] == 0.5


def test_empty_and_irrelevant_searches_are_scored_zero():
    for chunks in [[], [row("OTHER")]]:
        result = evaluate.score_query(example_case(), chunks)
        assert result["status"] == "ok"
        assert result["recall_at_5"] == 0
        assert result["hit_at_5"] == 0
        assert result["reciprocal_rank_at_5"] == 0


def test_a_sixth_chunk_cannot_improve_the_top_five_score():
    with pytest.raises(ValueError, match="at most five"):
        evaluate.score_query(example_case(), [row("OTHER")] * 5 + [row("DOC-A")])


def test_unauthorized_returned_chunk_is_a_scope_failure():
    with pytest.raises(search.SearchScopeError):
        evaluate.score_query(example_case(), [row("DOC-A", "BETA")])


def test_empty_relevance_set_is_rejected_instead_of_inventing_a_score():
    with pytest.raises(ValueError, match="at least one"):
        evaluate.score_query(example_case([]), [])


def test_canonical_fixture_is_loaded_without_rewriting_labels():
    cases = evaluate.load_cases(load_manifest())

    assert len(cases) == 20
    assert cases == json.loads(evaluate.GOLD_PATH.read_text(encoding="utf-8"))


def test_invalid_case_count_ids_references_and_projects_are_rejected(tmp_path):
    manifest = load_manifest()
    original = evaluate.load_cases(manifest)
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(original[:-1]), encoding="utf-8")
    with pytest.raises(ValueError, match="all 20"):
        evaluate.load_cases(manifest, path)

    for field, value in [
        ("query_id", original[1]["query_id"]), ("project_id", "UNKNOWN"),
        ("question", "  "), ("relevant_doc_ids", []),
        ("relevant_doc_ids", ["MISSING"]), ("relevant_doc_ids", ["REQ-02"]),
        ("relevant_doc_ids", ["REQ-01", "REQ-01"]),
    ]:
        cases = json.loads(json.dumps(original))
        cases[0][field] = value
        path.write_text(json.dumps(cases), encoding="utf-8")
        with pytest.raises(ValueError):
            evaluate.load_cases(manifest, path)


def test_all_six_cross_project_probes_are_denied_before_database_or_provider(monkeypatch):
    connector = Mock()
    monkeypatch.setattr(search, "connect_database", connector)
    client = Mock()
    checks = evaluate.permission_cases()

    evaluate.check_permissions(checks)

    assert len(checks) == 6
    assert all(check["status"] == "denied" for check in checks)
    connector.assert_not_called()
    client.embeddings.create.assert_not_called()


def test_generic_errors_and_empty_successes_do_not_count_as_permission_denials(monkeypatch):
    searcher = Mock(side_effect=RuntimeError("Private details"))
    monkeypatch.setattr(evaluate, "search_documents", searcher)
    checks = evaluate.permission_cases()
    evaluate.check_permissions(checks)
    assert all(check["status"] == "error" for check in checks)

    searcher.side_effect = None
    searcher.return_value = []
    checks = evaluate.permission_cases()
    evaluate.check_permissions(checks)
    assert all(check["status"] == "unexpectedly_allowed" for check in checks)
