"""Offline long-suite isolation, fixture fidelity and independent evidence scoring."""

from dataclasses import asdict, replace
import json
from unittest.mock import MagicMock, Mock
from uuid import UUID

import pytest

from week4 import admin
from week4.infra import database, embeddings, provider
from week4.evaluation import evaluate, long_data, run
from week4.ingestion.chunking import chunk_text, chunking_hash
from week4.ingestion.documents import hash_text, load_documents
from week4.ingestion.saved_embeddings import load_saved_vectors, saved_fingerprint
from week4.rag.search import RetrievalResult, SearchHit
from week4.tests.test_eval_run import flow
from week4.tests.test_saved_embeddings import fixture as saved_fixture

VECTOR = [1.0] + [0.0] * 1535


def test_fixture_projection_preserves_questions_answers_quotes_and_document_text():
    documents, expected = long_data.source_projection()
    suite = long_data.load_suite()
    original = json.loads(long_data.SOURCE_QUESTIONS.read_text(encoding="utf-8"))
    assert len(documents) == 10 and len(suite["cases"]) == 40
    assert sum(len({s["doc_id"] for s in c["evidence"]}) > 1 for c in suite["cases"]) == 10
    for source, adapted in zip(original["cases"], expected["cases"], strict=True):
        for name in ("query_id", "question", "expected_answer", "primary_doc_id", "evidence"):
            assert source[name] == adapted[name]
        assert adapted["project_id"] == long_data.PROJECT_MAP[source["project_id"]]
        assert adapted["actor_user_id"] == long_data.ACTORS[source["project_id"]]
    assert all(d["project_id"].startswith("W4-LONG-") for d in documents)
    assert sum(len(c["required_evidence_spans"]) for c in suite["cases"]) == 103
    assert evaluate.suite_data()["cases"][0]["project_id"] == "ALPHA"


@pytest.mark.parametrize("field", ["question", "expected_answer", "project_id", "document_body"])
def test_changed_derived_gold_or_text_is_rejected(tmp_path, monkeypatch, field):
    monkeypatch.setattr(long_data, "OUTPUT_ROOT", tmp_path)
    long_data.prepare()
    path = tmp_path / ("documents.json" if field == "document_body" else "cases.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    if field == "document_body":
        data[0]["body"] += " changed"
    else:
        data["cases"][0][field] = "changed"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="projection"):
        long_data.load_suite()


def test_default_long_plan_is_offline_and_uses_dedicated_actors(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("Offline only"))
    monkeypatch.setattr(database, "connect_database", forbidden)
    monkeypatch.setattr(provider, "load_settings", forbidden)
    monkeypatch.setattr(provider, "create_client", forbidden)
    plan = run.plan(suite="long")
    assert plan["case_count"] == 40 and plan["model_calls"] == plan["database_calls"] == 0
    assert evaluate.case_actor(evaluate.suite_data("long")["cases"][0]) == "w4-long-alpha"
    forbidden.assert_not_called()


def test_long_packet_has_40_case_denominator_and_no_canonical_pass_claim(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "RUNS_ROOT", tmp_path)
    directory = evaluate.prepare_review(suite="long")
    summary = evaluate.score_review(directory)
    assert summary["pending_cases"] == 40
    assert summary["correct_outcomes"]["total"] == summary["factual_answers"]["total"] == 40
    assert summary["appropriate_unknowns"]["total"] == summary["canonical_denials"]["total"] == 0
    assert summary["canonical_thresholds_met"] is None
    assert summary["canonical_scores"] == "unchanged_and_separate"
    assert summary["required_evidence_coverage"]["total_spans"] == 103


def test_span_coverage_joins_adjacent_chunks_but_requires_both_documents(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "RUNS_ROOT", tmp_path)
    suite = evaluate.suite_data("long")
    case = next(c for c in suite["cases"] if len({s["doc_id"] for s in c["evidence"]}) > 1)
    documents = {d.doc_id: d for d in load_documents(suite["document_path"])}
    spans = case["required_evidence_spans"]
    hits = []
    for span in spans:
        doc = documents[span["doc_id"]]
        start, end = span["start_char"], span["end_char"]
        middle = (start + end) // 2
        for left, right in [(start, middle), (middle, end)]:
            text = doc.body[left:right]
            hits.append(SearchHit(doc.doc_id, doc.project_id, doc.title, doc.source, 1, UUID(int=len(hits)+1),
                                  len(hits), left, right, hash_text(text), text, 0.1))
    for missing_document in [False, True]:
        directory = evaluate.prepare_review(suite="long")
        selected = [h for h in hits if not missing_document or h.doc_id == spans[0]["doc_id"]]
        retrieved = RetrievalResult(case["question"], case["project_id"], tuple(selected), 0)
        evaluate.record_case(directory, case["question_id"], retrieved=retrieved,
                             failure=RuntimeError("Synthetic generation failure"))
        summary = evaluate.score_review(directory)
        check = next(c for c in summary["required_evidence_coverage"]["cases"] if c["case_id"] == case["question_id"])
        assert check["all_covered"] is (not missing_document)
        assert summary["correct_outcomes"]["correct"] == 0  # Retrieval coverage is independent of answer success.


def test_saved_vectors_can_be_read_from_original_project_without_relabeling_it(tmp_path):
    doc, path, _ = saved_fixture(tmp_path)
    scoped = replace(doc, project_id="W4-LONG-ALPHA")
    assert load_saved_vectors(tmp_path, [scoped]) == {}
    assert load_saved_vectors(tmp_path, [scoped], source_project="ALPHA") == {hash_text(doc.body): VECTOR}
    assert json.loads(path.read_text())["project_id"] == "ALPHA"
    assert scoped.project_id == "W4-LONG-ALPHA"
    with pytest.raises(ValueError, match="within"):
        load_saved_vectors(tmp_path, [scoped], source_project="../outside")


def test_query_cache_export_validates_metadata_and_preserves_exact_question(tmp_path):
    original = json.loads(long_data.SOURCE_QUESTIONS.read_text(encoding="utf-8"))["cases"][0]
    key = saved_fingerprint(original["question"])
    path = tmp_path / original["project_id"] / (key + ".json")
    path.parent.mkdir()
    record = {"project_id": original["project_id"], "model": embeddings.EMBEDDING_MODEL,
              "dimensions": 1536, "fingerprint": key, "embedding": VECTOR}
    path.write_text(json.dumps(record))
    output = tmp_path / "export.json"
    assert long_data.export_query_cache(tmp_path, output) == 1
    assert run.load_query_cache(output)[hash_text(original["question"])]["question"] == original["question"]
    record["model"] = "wrong"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="metadata"):
        long_data.export_query_cache(tmp_path, tmp_path / "invalid.json")


def configure_long_flow(state):
    suite = evaluate.suite_data("long")
    documents = load_documents(suite["document_path"])
    state.members = [{**member, "is_active": True} for member in suite["memberships"]]
    state.documents = documents
    state.corpus = [{**asdict(doc), "chunking_hash": chunking_hash(), "version": 1,
                     "chunk_count": len(chunk_text(doc.body))} for doc in documents]
    return suite


def test_cached_long_execution_uses_project_search_and_never_sends_gold_to_model(flow):
    suite = configure_long_flow(flow.state)
    case = suite["cases"][0]
    cache = flow.tmp_path / "query.json"
    cache.write_text(json.dumps({"model": embeddings.EMBEDDING_MODEL, "dimensions": 1536,
        "entries": [{"question": case["question"], "text_hash": hash_text(case["question"]), "vector": VECTOR}]}))
    result = run.run_evaluation(suite="long", case_ids=[case["question_id"]], query_cache=cache,
        allow_provider=True, max_requests=1, max_input_tokens=10000, max_output_tokens=1024,
        client=flow.client, model="fake-model", evidence_kind="mocked")
    assert result["execution"]["status"] == "finished"
    assert flow.evidence_queries == [("W4-LONG-ALPHA", "w4-long-alpha")]
    flow.embed.assert_not_called()
    flow.generate.assert_called_once()
    payload = flow.generate.call_args.kwargs["input"]
    user = json.loads(payload[1]["content"])
    assert set(user) == {"project_id", "question", "sources"}
    assert case["expected_answer"] not in json.dumps(payload)
    assert "required_evidence_spans" not in json.dumps(payload)
    assert result["review_summary"]["correct_outcomes"]["total"] == 40
    assert result["execution"]["budget"]["requests"] == 1


def test_long_preflight_rejects_extra_short_project_grant_before_calls(flow):
    configure_long_flow(flow.state)
    flow.state.members.append({"user_id": "w4-long-alpha", "project_id": "ALPHA", "is_active": True})
    result = run.run_evaluation(suite="long", case_ids=["LONG-HARD-01"], allow_provider=True,
        max_requests=2, max_input_tokens=10000, max_output_tokens=1024,
        client=flow.client, model="fake-model", evidence_kind="mocked")
    assert result["execution"]["error_reason"] == "membership_mismatch"
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


def test_long_seed_is_additive_and_does_not_grant_original_project_access(monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(database, "connect_database", Mock(return_value=connection))
    admin.seed_long_tests()
    calls = connection.__enter__.return_value.cursor.return_value.__enter__.return_value.execute.call_args_list
    assert len(calls) == 9
    assert all(call.args[0].lstrip().startswith("INSERT") for call in calls)
    grants = [call.args[1] for call in calls if "INSERT INTO week4.project_memberships" in call.args[0]]
    assert set(grants) == {(long_data.ACTORS[name], project) for name, project in long_data.PROJECT_MAP.items()}
