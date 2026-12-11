"""Offline billing evidence: arithmetic, failures, cache reuse and real app wiring."""

from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from openai import OpenAIError
import pytest

from week4.infra import costs, embeddings
from week4.ingestion.documents import hash_text
from week4.rag import answer
from week4.tests.test_answer import prepared, fake_response
from week4.tests.test_eval_run import flow as evaluation_flow, run as run_evaluation
from week4.tests.test_api_ask import flow as api_flow, post
from week4.tests.test_pipeline import scenario, run as run_ingestion


def records(directory):
    return [json.loads(line) for line in (directory / "requests.jsonl").read_text().splitlines()]


def usage(*, cached=0, writes=0):
    return costs.RequestUsage(model="gpt-6-luna", input_tokens=1401,
                              output_tokens=42, cached_input_tokens=cached, cache_write_tokens=writes)


def test_decimal_calculation_preserves_tiny_embedding_cost_and_rate_snapshot(tmp_path):
    log = costs.CostLog(tmp_path, evidence_kind="mocked")
    with costs.track(log, operation="embedding", model=embeddings.EMBEDDING_MODEL, reference_id="RAG-01") as billing:
        billing.capture(SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
            usage=SimpleNamespace(prompt_tokens=9), _request_id="req_embedding"), "embedding")
    row = records(tmp_path)[0]
    assert row["estimated_cost_usd"] == "0.00000018"
    assert row["rates"]["input_per_million"] == "0.02"
    assert row["provider_request_id"] == "req_embedding"
    assert row["reference_id"] == "RAG-01" and row["evidence_kind"] == "mocked"
    log.pricing["models"][embeddings.EMBEDDING_MODEL]["input_per_million"] = "99"
    assert records(tmp_path)[0]["rates"]["input_per_million"] == "0.02"


def test_cached_and_cache_write_tokens_have_separate_rates(tmp_path):
    log = costs.CostLog(tmp_path)
    priced = costs.estimate(usage(cached=1000, writes=100), "gpt-6-luna", log.pricing)
    expected = (Decimal(301)*Decimal("0.10") + Decimal(1000)*Decimal("0.01")
                + Decimal(100)*Decimal("0.125") + Decimal(42)*Decimal("0.50"))/Decimal(1000000)
    assert Decimal(priced["estimated_cost_usd"]) == expected
    assert priced["cost_status"] == "estimated"


def test_missing_cache_details_are_explicit_assumptions_not_reported_zeros(tmp_path):
    log = costs.CostLog(tmp_path)
    with costs.track(log, operation="answer", model="gpt-6-luna") as billing:
        response = fake_response()
        response.model = "gpt-6-luna"
        billing.capture(response, "answer")
    row = records(tmp_path)[0]
    assert row["cached_input_tokens"] is None and row["cache_write_tokens"] is None
    assert row["cost_status"] == "estimated_cache_details_missing"
    assert costs.summarize(tmp_path)["cache_assumption_requests"] == 1


@pytest.mark.parametrize("change,status", [
    ({"model": "unknown-model"}, "unknown_model"),
    ({"input_tokens": None}, "unknown_usage"),
    ({"output_tokens": None}, "unknown_usage"),
    ({"cached_input_tokens": 2000}, "invalid_cache_usage"),
    ({"input_tokens": 300000}, "unsupported_pricing_conditions"),
    ({"service_tier": "priority"}, "unsupported_pricing_conditions"),
])
def test_unknown_or_unsupported_costs_stay_unknown(tmp_path, change, status):
    log = costs.CostLog(tmp_path)
    data = usage()
    for key, value in change.items():
        setattr(data, key, value)
    result = costs.estimate(data, "gpt-6-luna", log.pricing)
    assert result["cost_status"] == status
    assert result["estimated_cost_usd"] is None


def test_provider_timeout_is_logged_once_without_private_error_text(tmp_path):
    client = Mock()
    create = client.with_options.return_value.embeddings.create
    error = OpenAIError("private-key-and-prompt-must-not-be-logged")
    error.request_id = "req_failed"
    create.side_effect = error
    log = costs.CostLog(tmp_path)
    with pytest.raises(embeddings.EmbeddingRequestError):
        embeddings.create_missing_embeddings(client, {hash_text("hello"): "hello"},
            max_texts=1, max_input_tokens=10, cost_log=log, reference_id="DOC-1", project_id="ALPHA")
    row = records(tmp_path)[0]
    assert row["status"] == "failed" and row["provider_request_id"] == "req_failed"
    assert row["estimated_cost_usd"] is None and row["input_tokens"] is None
    assert "private-key" not in (tmp_path / "requests.jsonl").read_text()
    summary = costs.summarize(tmp_path)
    assert summary["estimated_total_usd"] is None and summary["unknown_cost_requests"] == 1
    create.assert_called_once()


def test_invalid_answer_still_records_known_billable_usage(tmp_path):
    client = Mock()
    response = fake_response('{"status":"answered","claims":[]}')
    response.model = "gpt-6-luna"
    client.with_options.return_value.responses.create.return_value = response
    with pytest.raises(answer.GenerationFailure):
        answer.generate_answer(prepared(), client=client, model="gpt-6-luna", max_output_tokens=128,
                               cost_log=costs.CostLog(tmp_path))
    row = records(tmp_path)[0]
    assert row["status"] == "failed" and row["input_tokens"] == 600
    assert row["response_id"] == "resp_fake" and row["estimated_cost_usd"] is not None
    assert "raw_response" not in row and "claims" not in row


def test_local_cache_empty_context_and_disabled_work_create_no_paid_rows(tmp_path):
    log = costs.CostLog(tmp_path)
    embeddings.create_missing_embeddings(None, {}, cost_log=log)
    answer.generate_answer(prepared(empty=True), cost_log=log)
    with pytest.raises(PermissionError):
        embeddings.create_missing_embeddings(None, {hash_text("hello"): "hello"}, cost_log=log)
    assert records(tmp_path) == []
    assert costs.summarize(tmp_path)["estimated_total_usd"] == "0"


def test_unwritable_log_blocks_provider_call_before_it_starts(tmp_path, monkeypatch):
    log = costs.CostLog(tmp_path)
    original = Path.open

    def blocked(path, *args, **kwargs):
        if path.name == "requests.jsonl":
            raise PermissionError("private-path")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", blocked)
    client = Mock()
    with pytest.raises(costs.CostLoggingError):
        embeddings.create_missing_embeddings(client, {hash_text("hello"): "hello"},
            max_texts=1, max_input_tokens=10, cost_log=log)
    client.with_options.assert_not_called()


def test_evaluation_logs_both_calls_and_reused_question_only_adds_answer(evaluation_flow):
    result = run_evaluation(evaluation_flow, ["RAG-01", "RAG-13"], model="gpt-6-luna")
    rows = records(Path(result["directory"]))
    assert [r["operation"] for r in rows] == ["embedding", "answer", "answer"]
    assert [r["reference_id"] for r in rows] == ["RAG-01", "RAG-01", "RAG-13"]
    assert all(r["evidence_kind"] == "mocked" and r["project_id"] == "ALPHA" for r in rows)
    assert result["execution"]["costs"]["requests"] == 3
    assert result["review_summary"]["costs"]["requests"] == 3


def test_http_flow_saves_private_costs_without_adding_them_to_answer(api_flow, monkeypatch):
    from week4 import api
    original = costs.CostLog
    monkeypatch.setattr(costs, "CostLog", lambda directory: original(directory, evidence_kind="mocked"))
    response = post(api_flow)
    assert response.status_code == 200
    directory = next(api.COST_RUNS_ROOT.iterdir())
    rows = records(directory)
    assert [r["operation"] for r in rows] == ["embedding", "answer"]
    assert json.loads((directory / "cost_summary.json").read_text())["requests"] == 2
    assert "costs" not in response.json() and "rates" not in response.text


def test_old_packets_have_no_invented_zero_cost(tmp_path):
    assert costs.summarize(tmp_path) == {"status": "not_recorded"}


def test_ingestion_passes_document_identity_to_real_embedding_helper(tmp_path, monkeypatch):
    state = scenario(monkeypatch)
    result = run_ingestion(state, max_new_texts=1, max_input_tokens=10,
                           cost_log=costs.CostLog(tmp_path, evidence_kind="mocked"))
    assert result.status == "updated"
    row = records(tmp_path)[0]
    assert row["reference_id"] == "DOC-1" and row["project_id"] == "ALPHA"
    assert row["operation"] == "embedding" and row["input_tokens"] is not None


def test_known_subtotal_survives_an_unknown_request(tmp_path):
    log = costs.CostLog(tmp_path, evidence_kind="mocked")
    with costs.track(log, operation="embedding", model=embeddings.EMBEDDING_MODEL) as billing:
        billing.capture(SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
            usage=SimpleNamespace(prompt_tokens=9)), "embedding")
    with costs.track(log, operation="answer", model="gpt-6-luna"):
        pass  # The provider returned no usable usage fields.
    summary = costs.summarize(tmp_path)
    assert summary["known_subtotal_usd"] == "0.00000018"
    assert summary["estimated_total_usd"] is None and summary["unknown_cost_requests"] == 1


@pytest.mark.parametrize("price", ["NaN", "-0.02", "not-a-price"])
def test_bad_price_configuration_is_rejected_before_request_logging(tmp_path, monkeypatch, price):
    pricing = json.loads(costs.PRICING_PATH.read_text())
    pricing["models"][embeddings.EMBEDDING_MODEL]["input_per_million"] = price
    path = tmp_path / "pricing.json"
    path.write_text(json.dumps(pricing))
    monkeypatch.setattr(costs, "PRICING_PATH", path)
    with pytest.raises(costs.CostLoggingError):
        costs.CostLog(tmp_path / "run")
    assert not (tmp_path / "run/requests.jsonl").exists()
