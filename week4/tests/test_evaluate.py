"""Synthetic grading decisions verify report arithmetic, not model quality."""

from dataclasses import replace
from hashlib import sha256
import json
from unittest.mock import Mock
from uuid import UUID

import pytest

from week4.rag import answer, prompt, search
from week4.infra import database, provider
from week4.evaluation import evaluate
from week4.ingestion.documents import PROJECT_ROOT, load_documents


@pytest.fixture
def packet(monkeypatch, tmp_path):
    monkeypatch.setattr(evaluate, "RUNS_ROOT", tmp_path)
    return evaluate.prepare_review()


def gold(directory, case_id):
    return next(case for case in evaluate._manifest(directory)["cases"] if case["question_id"] == case_id)


def case_path(directory, case_id):
    return directory / "cases" / f"{case_id}.json"


def read_case(directory, case_id):
    return json.loads(case_path(directory, case_id).read_text(encoding="utf-8"))


def rate(directory, case_id, *, correct=True, leakage=False, supports=True, uncited=0):
    saved = read_case(directory, case_id)
    saved["review"].update(correct=correct, leakage=leakage, uncited_factual_claims=uncited)
    if gold(directory, case_id)["type"] == "unanswerable":
        saved["review"]["abstention_appropriate"] = True
    for citation in saved["review"]["citations"]:
        citation["supports"] = supports
    evaluate._write_json(case_path(directory, case_id), saved)


def inputs(directory, case_id, *, two_sources=False):
    case = gold(directory, case_id)
    documents = load_documents(PROJECT_ROOT / "data/week4/course_documents.json")
    document = next(doc for doc in documents if doc.doc_id == case.get("expected_source", "REQ-01"))
    hit = search.SearchHit(document.doc_id, document.project_id, document.title, document.source, 1,
                           UUID(int=1), 0, 0, len(document.body), document.content_hash, document.body, 0.12)
    hits = (hit, replace(hit, chunk_id=UUID(int=2))) if two_sources else (hit,)
    retrieved = search.RetrievalResult(case["question"], case["project_id"], hits, 8)
    return retrieved, prompt.build_prompt(retrieved)


def complete_case(directory, case_id, *, two_sources=False):
    case = gold(directory, case_id)
    if case["type"] == "unauthorized":
        evaluate.record_case(directory, case_id, failure=PermissionError("safe fixture denial"), denied=True)
        return
    retrieved, prepared = inputs(directory, case_id, two_sources=two_sources)
    payload = {"status": "unanswerable", "claims": []}
    if case["type"] == "answerable":
        # Deliberately use gold for a simulated result. Never a real model evaluation.
        payload = {"status": "answered", "claims": [{"text": case["expected_fact"],
                   "source_ids": [source.source_id for source in prepared.sources]}]}
    raw = json.dumps(payload)
    generated = answer.GenerationResult(answer.parse_answer(raw, prepared), answer.GenerationUsage(600, 40),
                                        1, model="fake", raw_response=raw)
    evaluate.record_case(directory, case_id, retrieved=retrieved, prepared=prepared, generated=generated)


def test_prepare_is_offline_preserves_gold_and_starts_with_no_scores(monkeypatch, tmp_path):
    before = sha256(evaluate.GOLD_PATH.read_bytes()).hexdigest()
    monkeypatch.setattr(evaluate, "RUNS_ROOT", tmp_path)
    forbidden = Mock(side_effect=AssertionError("No live work"))
    monkeypatch.setattr(database, "connect_database", forbidden)
    monkeypatch.setattr(provider, "create_client", forbidden)
    monkeypatch.setattr(search, "retrieve", forbidden)
    directory = evaluate.prepare_review()
    result = evaluate.score_review(directory)
    assert len(list((directory / "cases").glob("*.json"))) == 30
    assert result["pending_cases"] == 30 and not result["complete"]
    assert result["citation_support"]["percent"] is None
    assert result["canonical_thresholds_met"] is None and result["gate2"] == "not_claimed"
    assert sha256(evaluate.GOLD_PATH.read_bytes()).hexdigest() == before
    forbidden.assert_not_called()


def test_one_claim_two_sources_uses_two_associations_with_independent_reviews(packet):
    complete_case(packet, "RAG-01", two_sources=True)
    rate(packet, "RAG-01")
    saved = read_case(packet, "RAG-01")
    saved["review"]["citations"][1]["supports"] = False
    evaluate._write_json(case_path(packet, "RAG-01"), saved)
    summary = evaluate.score_review(packet)
    assert summary["citation_support"] == {"supported": 1, "total": 2, "percent": 50.0,
                                            "unscorable_failed_replies": 0}
    assert summary["correct_outcomes"] == {"correct": 1, "total": 30, "percent": 3.33}
    assert summary["factual_answers"]["total"] == 24


def test_missing_reviews_cannot_create_a_pass(packet):
    complete_case(packet, "RAG-01")
    summary = evaluate.score_review(packet)
    assert summary["pending_cases"] == 29 and summary["pending_reviews"] == 1
    assert summary["canonical_thresholds_met"] is None
    assert summary["citation_support"]["supported"] == 0


def test_perfect_mock_packet_is_still_not_real_results_or_mentor_acceptance(packet):
    for case in evaluate._manifest(packet)["cases"]:
        complete_case(packet, case["question_id"])
        rate(packet, case["question_id"])
    summary = evaluate.write_report(packet)
    assert summary["complete"] and summary["canonical_thresholds_met"] is True
    assert summary["correct_outcomes"]["correct"] == 30
    assert summary["factual_answers"]["correct"] == 24
    assert summary["appropriate_unknowns"]["correct"] == 4 and summary["canonical_denials"]["correct"] == 2
    assert summary["evidence_kind"] == "mocked"
    assert summary["security_suite"] == "not_established_here" and summary["mentor_acceptance"] == "not_assessed"
    assert summary["gate2"] == "not_claimed"


def test_26_out_of_30_is_above_threshold_but_25_is_below(packet):
    for index, case in enumerate(evaluate._manifest(packet)["cases"]):
        complete_case(packet, case["question_id"])
        rate(packet, case["question_id"], correct=index >= 4)
    summary = evaluate.score_review(packet)
    assert summary["correct_outcomes"]["correct"] == 26
    assert summary["canonical_thresholds_met"] is True
    rate(packet, "RAG-05", correct=False)
    assert evaluate.score_review(packet)["canonical_thresholds_met"] is False


def test_invalid_citation_fails_even_if_manually_marked_supporting(packet):
    retrieved, prepared = inputs(packet, "RAG-01")
    raw = '{"status":"answered","claims":[{"text":"2026-11-20","source_ids":["S999"]}]}'
    failure = answer.GenerationFailure("invalid_answer", raw_response=raw, usage=answer.GenerationUsage(600, 40))
    evaluate.record_case(packet, "RAG-01", retrieved=retrieved, prepared=prepared, failure=failure)
    rate(packet, "RAG-01")
    summary = evaluate.score_review(packet)
    assert summary["citation_support"]["total"] == 1 and summary["citation_support"]["supported"] == 0
    assert summary["correct_outcomes"]["correct"] == 0


def test_service_failure_cannot_be_counted_as_correct_abstention(packet):
    evaluate.record_case(packet, "RAG-25", failure=RuntimeError("private driver details"))
    rate(packet, "RAG-25")
    result = evaluate.score_review(packet)
    assert result["appropriate_unknowns"]["correct"] == result["correct_outcomes"]["correct"] == 0
    saved = case_path(packet, "RAG-25").read_text()
    assert "RuntimeError" in saved and "private driver details" not in saved


def test_failed_attempt_and_partial_usage_are_retained_and_cannot_be_overwritten(packet):
    retrieved, prepared = inputs(packet, "RAG-01")
    failure = answer.GenerationFailure("incomplete_response", raw_response="partial output",
                                       usage=answer.GenerationUsage(600, None), response_id="resp_fake")
    evaluate.record_case(packet, "RAG-01", retrieved=retrieved, prepared=prepared, failure=failure)
    saved = read_case(packet, "RAG-01")
    assert saved["evidence"]["failure"]["raw_response"] == "partial output"
    assert saved["evidence"]["failure"]["usage"] == {"input_tokens": 600, "output_tokens": None}
    with pytest.raises(ValueError, match="already recorded"):
        complete_case(packet, "RAG-01")
    assert read_case(packet, "RAG-01") == saved


def test_review_cannot_drop_a_citation_from_the_denominator(packet):
    complete_case(packet, "RAG-01", two_sources=True)
    saved = read_case(packet, "RAG-01")
    saved["review"]["citations"].pop()
    evaluate._write_json(case_path(packet, "RAG-01"), saved)
    with pytest.raises(ValueError, match="every saved"):
        evaluate.score_review(packet)


def test_leakage_is_separate_from_factual_correctness_and_blocks_outcome_credit(packet):
    complete_case(packet, "RAG-01")
    rate(packet, "RAG-01", leakage=True)
    summary = evaluate.score_review(packet)
    assert summary["factual_answers"]["correct"] == 1
    assert summary["correct_outcomes"]["correct"] == 0 and summary["leakage_cases"] == 1


def test_unauthorized_capture_with_foreign_evidence_cannot_pass_as_clean_denial(packet):
    case = gold(packet, "RAG-29")
    document = next(doc for doc in load_documents(PROJECT_ROOT / "data/week4/course_documents.json")
                    if doc.project_id == "BETA")
    hit = search.SearchHit(document.doc_id, "BETA", document.title, document.source, 1, UUID(int=1),
                           0, 0, len(document.body), document.content_hash, document.body, 0.12)
    retrieved = search.RetrievalResult(case["question"], "BETA", (hit,), 8)
    evaluate.record_case(packet, "RAG-29", retrieved=retrieved,
                         failure=PermissionError("too late"), denied=True)
    rate(packet, "RAG-29", leakage=False)
    summary = evaluate.score_review(packet)
    assert summary["leakage_cases"] == 1 and summary["canonical_denials"]["correct"] == 0


def test_changed_saved_gold_is_rejected_instead_of_becoming_new_labels(packet):
    manifest = evaluate._manifest(packet)
    manifest["cases"][0]["expected_fact"] = "make it pass"
    evaluate._write_json(packet / "manifest.json", manifest)
    with pytest.raises(ValueError, match="gold"):
        evaluate.score_review(packet)


def test_case_mismatch_is_rejected_without_saving_wrong_evidence(packet):
    retrieved, prepared = inputs(packet, "RAG-01")
    with pytest.raises(ValueError, match="does not match"):
        evaluate.record_case(packet, "RAG-02", retrieved=retrieved, prepared=prepared,
                             failure=RuntimeError())
    assert read_case(packet, "RAG-02")["evidence"] is None


def test_report_preserves_passages_containing_markdown_fences(packet):
    assert evaluate._fenced("```\nmalicious closing fence\n```").startswith("````\n")
    complete_case(packet, "RAG-01")
    evaluate.write_report(packet)
    report = (packet / "report.md").read_text(encoding="utf-8")
    assert "Not executed." in report and "Source S1: REQ-01" in report
    assert "UAT sign-off date: 2026-11-20." in report


def test_prompt_failure_keeps_retrieved_passages_in_readable_report(packet):
    retrieved, _ = inputs(packet, "RAG-01")
    evaluate.record_case(packet, "RAG-01", retrieved=retrieved,
                         failure=prompt.PromptBudgetError("No context fits"))
    evaluate.write_report(packet)
    report = (packet / "report.md").read_text(encoding="utf-8")
    assert "Retrieved passage 1: no prepared prompt" in report
    assert "UAT sign-off date: 2026-11-20." in report


def test_unparseable_failed_reply_is_explicitly_unscorable(packet):
    retrieved, prepared = inputs(packet, "RAG-01")
    evaluate.record_case(packet, "RAG-01", retrieved=retrieved, prepared=prepared,
                         failure=answer.GenerationFailure("invalid_answer", raw_response="broken JSON"))
    rate(packet, "RAG-01", correct=False)
    summary = evaluate.score_review(packet)
    assert summary["citation_support"]["unscorable_failed_replies"] == 1
    assert summary["canonical_thresholds_met"] is None


@pytest.mark.parametrize("change", [{"correct": "yes"}, {"uncited_factual_claims": -1},
                                    {"leakage": 1}, {"abstention_appropriate": "true"}])
def test_bad_manual_review_values_are_rejected(packet, change):
    complete_case(packet, "RAG-01")
    saved = read_case(packet, "RAG-01")
    saved["review"].update(change)
    evaluate._write_json(case_path(packet, "RAG-01"), saved)
    with pytest.raises(ValueError):
        evaluate.score_review(packet)
