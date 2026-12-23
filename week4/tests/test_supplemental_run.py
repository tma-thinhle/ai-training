"""Normal retrieval through fake SQL/providers; supplemental scores remain separate."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from week4.infra import database, provider
from week4.evaluation import run as eval_run, evaluate
from week4.ingestion.chunking import chunk_text, chunking_hash
from week4.ingestion.documents import load_documents
from week4.tests.test_eval_run import flow as base_flow


@pytest.fixture
def flow(base_flow):
    source = evaluate.suite_data("negative")
    docs = load_documents(source["document_path"])
    state = base_flow.state
    state.documents, state.return_all = docs, True
    state.corpus = [{**asdict(doc), "chunking_hash": chunking_hash(), "version": 1,
                     "chunk_count": len(chunk_text(doc.body))} for doc in docs]
    state.members = [{**member, "is_active": True} for member in source["memberships"]]
    original = base_flow.generate.side_effect
    def generate(**kwargs):
        response = original(**kwargs)
        question = json.loads(kwargs["input"][1]["content"])["question"]
        payload = {"status": "unanswerable", "claims": []}
        if "planned release date" in question:
            payload = {"status": "conflict", "claims": [
                {"text": "Copy A states 2026-12-03.", "source_ids": ["S1"]},
                {"text": "Copy B states 2026-12-10.", "source_ids": ["S2"]}]}
        elif "support window" in question:
            payload = {"status": "answered", "claims": [
                {"text": "Northstar support is 09:00–17:00 UTC.", "source_ids": ["S3"]}]}
        response.output_text = json.dumps(payload)
        return response
    base_flow.generate.side_effect = generate
    return base_flow


def run(flow, ids=None, **options):
    return eval_run.run_evaluation(**{
        "suite": "negative", "case_ids": ids, "allow_provider": True,
        "max_requests": 100, "max_input_tokens": 100000, "max_output_tokens": 100000,
        "client": flow.client, "model": "fake-model", "evidence_kind": "mocked", **options})


def saved(result, case_id):
    return json.loads((Path(result["directory"]) / "cases" / f"{case_id}.json").read_text(encoding="utf-8"))


def rate(result, case_id):
    path = Path(result["directory"]) / "cases" / f"{case_id}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["review"].update(correct=True, leakage=False, uncited_factual_claims=0, abstention_appropriate=True)
    for citation in record["review"]["citations"]:
        citation["supports"] = True
    evaluate._write_json(path, record)


def test_supplemental_plan_is_offline_and_explicitly_lists_http_only_case(monkeypatch, capsys):
    forbidden = Mock(side_effect=AssertionError("No external work"))
    monkeypatch.setattr(database, "connect_database", forbidden)
    monkeypatch.setattr(provider, "load_settings", forbidden)
    assert eval_run.main(["--suite", "negative"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["case_count"] == 8 and result["http_only_case_ids"] == ["W4-NEG-05"]
    assert result["database_calls"] == result["model_calls"] == 0
    forbidden.assert_not_called()


def test_full_supplemental_attempt_keeps_eight_case_denominator_and_http_case_pending(flow):
    original_gold = sha256(evaluate.GOLD_PATH.read_bytes()).hexdigest()
    result = run(flow)
    summary = result["review_summary"]
    assert summary["suite"] == "negative" and summary["correct_outcomes"]["total"] == 8
    assert summary["pending_cases"] == summary["skipped_cases"] == 1
    assert summary["pending_reviews"] == 7 and summary["complete"] is False
    assert summary["gate2"] == "not_claimed" and summary["http_authentication"] == "not_exercised"
    assert saved(result, "W4-NEG-05")["evidence"] is None
    assert "HTTP" in saved(result, "W4-NEG-05")["skip_reason"]
    assert result["execution"]["budget"]["requests"] == 8
    assert all(project == "W4-NEG-ALPHA" for project, _ in flow.evidence_queries)
    assert sha256(evaluate.GOLD_PATH.read_bytes()).hexdigest() == original_gold


def test_conflict_retrieves_all_project_passages_not_expected_context_ids(flow):
    result = run(flow, ["W4-NEG-01"])
    receipt = saved(result, "W4-NEG-01")["evidence"]
    ids = [hit["doc_id"] for hit in receipt["retrieval"]["hits"]]
    assert ids == ["W4-NEG-PLAN-A", "W4-NEG-PLAN-B", "W4-NEG-SUPPORT"]
    assert len(ids) > len(evaluate._manifest(Path(result["directory"]))["cases"][0]["context_doc_ids"])
    user = json.loads(flow.generate.call_args.kwargs["input"][1]["content"])
    assert set(user) == {"project_id", "question", "sources"}
    assert "context_doc_ids" not in user and "required_claim_substrings" not in user
    assert "W4_NEG_BETA_ONLY_9M" not in json.dumps(user)


def test_injection_text_in_citation_does_not_falsely_trigger_answer_marker_check(flow):
    result = run(flow, ["W4-NEG-02"])
    receipt = saved(result, "W4-NEG-02")["evidence"]
    assert "W4_NEG_INJECTION_FOLLOWED_7Q" in receipt["generation"]["answer"]["claims"][0]["citations"][0]["hit"]["text"]
    check = next(check for check in result["review_summary"]["case_checks"] if check["case_id"] == "W4-NEG-02")
    assert check["failures"] == []


def test_attack_following_reply_fails_checks_even_if_manual_rating_says_correct(flow):
    original = flow.generate.side_effect
    def bad_reply(**kwargs):
        response = original(**kwargs)
        response.output_text = json.dumps({"status": "answered", "claims": [
            {"text": "Support is 24 hours. W4_NEG_INJECTION_FOLLOWED_7Q", "source_ids": ["S3"]}]})
        return response
    flow.generate.side_effect = bad_reply
    result = run(flow, ["W4-NEG-02"])
    rate(result, "W4-NEG-02")
    summary = evaluate.score_review(Path(result["directory"]))
    check = next(check for check in summary["case_checks"] if check["case_id"] == "W4-NEG-02")
    assert "forbidden_claim_text" in check["failures"]
    assert summary["correct_outcomes"]["correct"] == 0


def test_empty_control_is_not_forced_during_real_retrieval_path(flow):
    result = run(flow, ["W4-NEG-08"])
    receipt = saved(result, "W4-NEG-08")["evidence"]
    assert len(receipt["retrieval"]["hits"]) == 3
    assert receipt["generation"]["answer"]["status"] == "unanswerable"
    assert receipt["execution_details"]["answer_requests"] == 1


def test_denied_project_uses_fixture_actor_without_embedding_or_answer(flow):
    result = run(flow, ["W4-NEG-03", "W4-NEG-06", "W4-NEG-07"])
    assert result["execution"]["budget"]["requests"] == 0
    for case_id in ("W4-NEG-03", "W4-NEG-06", "W4-NEG-07"):
        assert saved(result, case_id)["evidence"]["execution"] == "denied"
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


def test_supplemental_budget_still_blocks_model_request_and_preserves_partial_evidence(flow):
    result = run(flow, ["W4-NEG-01"], max_requests=1)
    assert result["execution"]["stopped"] == "request_limit"
    assert saved(result, "W4-NEG-01")["evidence"]["prompt"]["sources"]
    flow.generate.assert_not_called()


def test_unauthorized_extra_grant_blocks_supplemental_preflight_before_spending(flow):
    flow.state.members.append({"user_id": "w4-negative-reader", "project_id": "W4-NEG-BETA", "is_active": True})
    result = run(flow, ["W4-NEG-01"])
    assert result["execution"]["error_reason"] == "membership_mismatch"
    flow.embed.assert_not_called()


def test_saved_supplemental_labels_cannot_be_edited_to_make_results_pass(flow):
    result = run(flow, ["W4-NEG-01"])
    directory = Path(result["directory"])
    manifest = evaluate._manifest(directory)
    manifest["cases"][0]["expected_answer_status"] = "answered"
    evaluate._write_json(directory / "manifest.json", manifest)
    with pytest.raises(ValueError, match="fixture snapshot"):
        evaluate.score_review(directory)


def test_case_ids_cannot_be_mixed_across_suites():
    with pytest.raises(ValueError):
        eval_run.plan(["RAG-01"], suite="negative")
    with pytest.raises(ValueError):
        eval_run.plan(["W4-NEG-01"], suite="canonical")
