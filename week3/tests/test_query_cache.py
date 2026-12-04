"""Check identity-scoped query-vector persistence without reusing ranked results."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from week3 import evaluate
from week3.embeddings import EMBEDDING_MODEL, new_embedding_stats
from week3.ingest import load_manifest


def stats():
    activity = new_embedding_stats()
    activity["query_cache_hits"] = 0
    return activity


def stand_in_client():
    client = Mock()
    client.embeddings.create.return_value = SimpleNamespace(
        model=EMBEDDING_MODEL, data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * 1535)],
        usage=SimpleNamespace(prompt_tokens=6),
    )
    return client


def test_new_query_vector_is_saved_and_reused_on_the_next_lookup(tmp_path):
    client = stand_in_client()
    activity = stats()
    question = "  Which database?\n"

    first = evaluate.get_query_vector(client, question, "ALPHA", tmp_path, activity)
    second = evaluate.get_query_vector(client, question, "ALPHA", tmp_path, activity)

    assert first == second
    client.embeddings.create.assert_called_once_with(
        model=EMBEDDING_MODEL, input=question, dimensions=1536, encoding_format="float",
    )
    assert activity["embedding_requests"] == 1
    assert activity["query_cache_hits"] == 1
    assert activity["reported_prompt_tokens"] == 6
    saved = json.loads(evaluate.query_cache_path(tmp_path, question, "ALPHA").read_text())
    assert saved["project_id"] == "ALPHA"
    assert saved["dimensions"] == 1536


def test_project_and_exact_text_changes_use_separate_cache_entries(tmp_path):
    client = stand_in_client()
    activity = stats()
    for question, project in [("Text A.", "ALPHA"), ("Text A.", "BETA"),
                              ("Text B.", "ALPHA"), (" Text A.", "ALPHA")]:
        evaluate.get_query_vector(client, question, project, tmp_path, activity)

    assert client.embeddings.create.call_count == 4
    assert len(list(tmp_path.glob("*/*.json"))) == 4


def test_corrupt_or_incompatible_cache_does_not_trigger_replacement_request(tmp_path):
    client = stand_in_client()
    evaluate.get_query_vector(client, "Which database?", "ALPHA", tmp_path, stats())
    path = evaluate.query_cache_path(tmp_path, "Which database?", "ALPHA")
    original = json.loads(path.read_text())
    client.embeddings.create.reset_mock()

    for field, value in [
        ("model", "different-model"), ("project_id", "BETA"), ("dimensions", 3),
        ("fingerprint", "wrong-key"), ("embedding", [1.0]), ("embedding", [0.0] * 1536),
    ]:
        cached = original.copy()
        cached[field] = value
        path.write_text(json.dumps(cached), encoding="utf-8")
        with pytest.raises(ValueError):
            evaluate.get_query_vector(client, "Which database?", "ALPHA", tmp_path, stats())
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        evaluate.get_query_vector(client, "Which database?", "ALPHA", tmp_path, stats())
    client.embeddings.create.assert_not_called()


def test_cached_only_missing_vector_is_an_error_without_creating_a_cache(tmp_path):
    with pytest.raises(ValueError, match="not cached"):
        evaluate.get_query_vector(None, "Which database?", "ALPHA", tmp_path, stats())
    assert list(tmp_path.iterdir()) == []


def test_invalid_provider_output_is_not_persisted(tmp_path):
    client = stand_in_client()
    client.embeddings.create.return_value.data[0].embedding = [1.0]
    with pytest.raises(ValueError, match="dimensions"):
        evaluate.get_query_vector(client, "Which database?", "ALPHA", tmp_path, stats())
    assert list(tmp_path.glob("*/*.json")) == []


def test_request_limit_prevents_an_unplanned_cache_miss_from_requesting_a_vector(tmp_path):
    client = stand_in_client()
    activity = stats()
    activity["embedding_request_limit"] = 0

    with pytest.raises(ValueError, match="request limit"):
        evaluate.get_query_vector(client, "Which database?", "ALPHA", tmp_path, activity)

    client.embeddings.create.assert_not_called()
    assert list(tmp_path.glob("*/*.json")) == []


def test_plan_preserves_twenty_cases_but_counts_twelve_distinct_embedding_inputs(tmp_path):
    cases = evaluate.load_cases(load_manifest())
    plan = evaluate.plan_evaluation(cases, tmp_path)

    assert plan["query_count"] == 20
    assert plan["unique_query_inputs"] == 12
    assert plan["maximum_new_embedding_requests"] == 12
    assert plan["negative_permission_checks"] == 6


def test_plan_reports_invalid_cache_as_blocked_instead_of_a_new_request(tmp_path):
    cases = evaluate.load_cases(load_manifest())
    case = cases[0]
    path = evaluate.query_cache_path(tmp_path, case["question"], case["project_id"])
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")

    plan = evaluate.plan_evaluation(cases, tmp_path)

    assert plan["invalid_cache_inputs"] == 1
    assert plan["maximum_new_embedding_requests"] == 11
