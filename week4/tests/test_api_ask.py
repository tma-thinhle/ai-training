"""HTTP-to-RAG flow with real helpers, scripted SQL and fake provider replies."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import UUID

from fastapi.testclient import TestClient
from openai import OpenAIError
from psycopg import OperationalError
import pytest

from week4 import api, benchmark
from week4.infra import database, embeddings, provider
from week4.ingestion.documents import PROJECT_ROOT, hash_text, load_documents

TOKEN = "A" * 43
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
BODY = {"project_id": "ALPHA", "question": "What is the planned release date?"}
RAW_ANSWER = {"status": "answered", "claims": [
    {"text": "ALPHA's planned release date is 2026-12-03.", "source_ids": ["S1"]}]}


@pytest.fixture
def flow(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "COST_RUNS_ROOT", tmp_path / "api-runs")
    doc = load_documents(PROJECT_ROOT / "data/week4/course_documents.json")[0]
    row = {"doc_id": doc.doc_id, "project_id": doc.project_id, "title": doc.title,
           "source": doc.source, "document_version": 1, "chunk_id": UUID(int=1),
           "position": 0, "start_char": 0, "end_char": len(doc.body), "text_hash": doc.content_hash,
           "text": doc.body, "source_matches": True, "distance": 0.12}
    token_row = {"user_id": "linh", "token_hash": sha256(TOKEN.encode()).hexdigest(), "is_active": True,
                 "expires_at": datetime.now(timezone.utc) + timedelta(hours=1), "revoked_at": None}
    connections, cursors = [], []
    # Initial auth, initial project gate, retrieval gate, search, final auth/project.
    for index in range(6):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.__exit__.return_value = False
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = deepcopy(token_row) if index in (0, 4) else {"allowed": True}
        cursor.fetchall.return_value = [row]
        connections.append(connection)
        cursors.append(cursor)
    connector = Mock(side_effect=connections)
    monkeypatch.setattr(database, "connect_database", connector)
    settings = Mock(return_value={"WEEK4_ENABLE_MODEL_CALLS": "1", "WEEK4_ANSWER_MODEL": "configured-test-model",
                                  "OPENAI_API_KEY": "dummy-not-a-credential"})
    monkeypatch.setattr(provider, "load_settings", settings)
    client = Mock()
    create_client = Mock(return_value=client)
    monkeypatch.setattr(provider, "create_client", create_client)
    embed = client.with_options.return_value.embeddings.create
    embed.return_value = SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
        data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * 1535)],
        usage=SimpleNamespace(prompt_tokens=8))
    generate = client.with_options.return_value.responses.create
    response = SimpleNamespace(id="resp_fake", status="completed", model="configured-test-model",
        output_text=json.dumps(RAW_ANSWER), usage=SimpleNamespace(input_tokens=600, output_tokens=40),
        output=[SimpleNamespace(type="message", role="assistant", status="completed",
                                content=[SimpleNamespace(type="output_text")])])
    generate.return_value = response
    with TestClient(api.app) as http:
        yield SimpleNamespace(http=http, connector=connector, connections=connections, cursors=cursors,
                              row=row, settings=settings, client=client, factory=create_client,
                              embed=embed, generate=generate, response=response)


def post(flow, body=None, headers=None):
    return flow.http.post("/ask", json=BODY if body is None else body, headers=HEADERS if headers is None else headers)


def test_authenticated_question_returns_claim_with_exact_reviewable_passage(flow):
    response = post(flow)
    assert response.status_code == 200, response.text
    result = response.json()
    assert set(result) == {"project_id", "status", "claims"}
    assert result["project_id"] == "ALPHA" and result["status"] == "answered"
    assert result["claims"][0]["text"] == RAW_ANSWER["claims"][0]["text"]
    citation = result["claims"][0]["citations"][0]
    assert (citation["source_id"], citation["doc_id"], citation["document_version"]) == ("S1", "REQ-01", 1)
    assert (citation["start_char"], citation["end_char"]) == (0, 493)
    assert citation["passage"] == flow.row["text"]
    assert citation["text_hash"] == flow.row["text_hash"]
    assert "resp_fake" not in response.text and TOKEN not in response.text
    flow.embed.assert_called_once()
    flow.generate.assert_called_once()
    assert flow.embed.call_args.kwargs["model"] == embeddings.EMBEDDING_MODEL
    assert flow.generate.call_args.kwargs["model"] == "configured-test-model"
    assert flow.generate.call_args.kwargs["max_output_tokens"] == api.MAX_ANSWER_TOKENS
    assert flow.connector.call_count == 6
    flow.client.close.assert_called_once()


def test_benchmark_captures_stages_through_the_actual_route(flow):
    status, sample = benchmark.sample_ask(flow.http, BODY, TOKEN)
    assert status == 200
    assert set(sample) == set(benchmark.STAGES) - {"db_connect"}
    assert sample["end_to_end"] >= sample["access"] + sample["retrieve"] + sample["prompt"] + sample["answer"]
    assert sample["retrieve"] >= sample["embed"] + sample["search_sql"] > 0
    flow.embed.assert_called_once()
    flow.generate.assert_called_once()


def test_missing_token_rejects_before_database_or_provider_configuration(flow):
    response = post(flow, headers={})
    assert response.status_code == 401
    flow.connector.assert_not_called()
    flow.settings.assert_not_called()
    flow.factory.assert_not_called()


def test_cross_project_and_spoofed_identity_are_denied_before_provider_setup(flow):
    flow.cursors[1].fetchone.return_value = {"allowed": False}
    response = post(flow, {**BODY, "project_id": "BETA"},
                    {**HEADERS, "X-User-ID": "minh", "X-Allowed-Project": "BETA"})
    assert response.status_code == 403
    assert response.json() == {"detail": "Project access denied."}
    assert flow.cursors[1].execute.call_args.args[1] == ("linh", "BETA")
    flow.settings.assert_not_called()
    flow.factory.assert_not_called()
    flow.embed.assert_not_called()


@pytest.mark.parametrize("extra", [{"user_id": "minh"}, {"model": "other"}, {"max_output_tokens": 4096},
                                   {"sources": []}, {"top_k": 20}])
def test_request_cannot_override_identity_model_budget_or_evidence(flow, extra):
    response = post(flow, {**BODY, **extra})
    assert response.status_code == 422
    flow.factory.assert_not_called()
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


@pytest.mark.parametrize("body", [{}, {"project_id": "ALPHA"}, {**BODY, "question": " "},
                                  {**BODY, "question": " word" * 513}, {**BODY, "project_id": 42}])
def test_invalid_or_oversized_body_is_rejected_without_provider_work(flow, body):
    assert post(flow, body).status_code == 422
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


@pytest.mark.parametrize("settings", [{}, {"WEEK4_ENABLE_MODEL_CALLS": "0"},
                                      {"WEEK4_ENABLE_MODEL_CALLS": "1", "WEEK4_ANSWER_MODEL": ""}])
def test_answering_stays_disabled_without_explicit_server_settings(flow, settings):
    flow.settings.return_value = settings
    assert post(flow).status_code == 503
    flow.factory.assert_not_called()
    flow.embed.assert_not_called()


def test_empty_retrieval_abstains_without_answer_generation(flow):
    flow.cursors[3].fetchall.return_value = []
    response = post(flow)
    assert response.status_code == 200
    assert response.json() == {"project_id": "ALPHA", "status": "unanswerable", "claims": []}
    flow.embed.assert_called_once()
    flow.generate.assert_not_called()


def test_model_abstention_remains_distinct_from_provider_failure(flow):
    flow.response.output_text = '{"status":"unanswerable","claims":[]}'
    response = post(flow)
    assert response.status_code == 200 and response.json()["status"] == "unanswerable"
    assert response.json()["claims"] == []


def test_conflict_returns_both_cited_claims_without_picking_a_winner(flow):
    text = flow.row["text"].replace("2026-12-03", "2026-12-10")
    second = {**flow.row, "doc_id": "CONFLICT-01", "chunk_id": UUID(int=2), "distance": 0.15,
              "text": text, "text_hash": hash_text(text), "end_char": len(text)}
    flow.cursors[3].fetchall.return_value = [flow.row, second]
    flow.response.output_text = json.dumps({"status": "conflict", "claims": [
        {"text": "One source reports December 3.", "source_ids": ["S1"]},
        {"text": "Another source reports December 10.", "source_ids": ["S2"]}]})
    response = post(flow)
    assert response.status_code == 200 and response.json()["status"] == "conflict"
    assert [claim["citations"][0]["doc_id"] for claim in response.json()["claims"]] == ["REQ-01", "CONFLICT-01"]
    assert "2026-12-10" in response.json()["claims"][1]["citations"][0]["passage"]


@pytest.mark.parametrize("change", ["revoked", "disabled", "expired"])
def test_token_invalidated_during_generation_prevents_answer_return(flow, change):
    def generate(**kwargs):
        row = flow.cursors[4].fetchone.return_value
        if change == "revoked":
            row["revoked_at"] = datetime.now(timezone.utc)
        elif change == "disabled":
            row["is_active"] = False
        else:
            row["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        return flow.response
    flow.generate.side_effect = generate
    response = post(flow)
    assert response.status_code == 401 and "claims" not in response.json()
    assert "2026-12-03" not in response.text and "REQ-01" not in response.text
    flow.client.close.assert_called_once()


def test_membership_revoked_during_generation_prevents_answer_and_citations(flow):
    flow.cursors[5].fetchone.return_value = {"allowed": False}
    response = post(flow)
    assert response.status_code == 403
    assert "claims" not in response.json() and "REQ-01" not in response.text


def test_access_revoked_during_question_embedding_stops_answer_generation(flow):
    flow.cursors[3].fetchone.return_value = {"allowed": False}
    response = post(flow)
    assert response.status_code == 403
    flow.embed.assert_called_once()
    flow.generate.assert_not_called()
    flow.cursors[3].fetchall.assert_not_called()


@pytest.mark.parametrize("stage", ["embedding", "generation", "invalid_answer", "incomplete"])
def test_model_failures_are_safe_502_errors_not_successful_unknowns(flow, stage):
    if stage == "embedding":
        flow.embed.side_effect = OpenAIError("fake-private-provider-detail")
    elif stage == "generation":
        flow.generate.side_effect = OpenAIError("fake-private-provider-detail")
    elif stage == "invalid_answer":
        flow.response.output_text = json.dumps({"status": "answered", "claims": [
            {"text": "fake-private-provider-detail", "source_ids": ["S999"]}]})
    else:
        flow.response.status = "incomplete"
    response = post(flow)
    assert response.status_code == 502
    assert response.json() == {"detail": "The model did not return a usable response."}
    assert "fake-private" not in response.text and "claims" not in response.json()
    flow.client.close.assert_called_once()


@pytest.mark.parametrize("stage", ["initial_permission", "search", "final_auth", "final_permission"])
def test_database_outage_is_unavailable_and_never_returns_generated_evidence(flow, stage):
    index = {"initial_permission": 1, "search": 3, "final_auth": 4, "final_permission": 5}[stage]
    flow.cursors[index].execute.side_effect = OperationalError("fake-private-database-url")
    response = post(flow)
    assert response.status_code == 503
    assert "fake-private" not in response.text and "claims" not in response.json()


def test_foreign_evidence_is_rejected_before_prompt_or_generation(flow):
    flow.cursors[3].fetchall.return_value = [{**flow.row, "project_id": "BETA"}]
    response = post(flow)
    assert response.status_code == 403
    flow.generate.assert_not_called()
    assert "REQ-01" not in response.text


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_ask_rejects_unsupported_write_methods(flow, method):
    assert flow.http.request(method, "/ask", headers=HEADERS).status_code == 405
    flow.connector.assert_not_called()
    flow.factory.assert_not_called()
