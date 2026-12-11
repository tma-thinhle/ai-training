"""Exercise batch limits and saved evidence with scripted DB/provider results only."""

from dataclasses import asdict
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import UUID

from openai import OpenAIError
from psycopg import OperationalError
import pytest

from week4.infra import database, embeddings, provider
from week4.evaluation import run as eval_run, evaluate
from week4.ingestion.chunking import chunk_text, chunking_hash, count_tokens
from week4.ingestion.documents import PROJECT_ROOT, hash_text, load_documents

VECTOR = [1.0] + [0.0] * 1535


@pytest.fixture
def flow(monkeypatch, tmp_path):
    monkeypatch.setattr(evaluate, "RUNS_ROOT", tmp_path / "runs")
    documents = load_documents(PROJECT_ROOT / "data/week4/course_documents.json")
    events, connections, evidence_queries = [], [], []
    members = [{"user_id": user, "project_id": project, "is_active": True}
               for project, user in evaluate.DEMO_USERS.items()]
    corpus = [{**asdict(doc), "chunking_hash": chunking_hash(), "version": 1,
               "chunk_count": len(chunk_text(doc.body))} for doc in documents]
    state = SimpleNamespace(members=members, corpus=corpus, documents=documents, return_all=False,
                            empty=False, read_failure=False,
                            late_denial=False, backend_secret="private-database-detail")

    def connect():
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.__exit__.side_effect = lambda *args: events.append("db_closed") or False
        cursor = connection.cursor.return_value.__enter__.return_value

        def execute(sql, params):
            if sql == eval_run.MEMBERSHIP_SQL:
                cursor.fetchall.return_value = [row for row in state.members if row["user_id"] in params[0]]
            elif sql == eval_run.CORPUS_SQL:
                cursor.fetchall.return_value = [row for row in state.corpus if row["project_id"] in params[0]]
            elif sql == eval_run.auth.PROJECT_ACCESS_SQL:
                user, project = params
                allowed = any(row["user_id"] == user and row["project_id"] == project
                              and row["is_active"] for row in state.members)
                if state.late_denial and events.count("answer"):
                    allowed = False
                cursor.fetchone.return_value = {"allowed": allowed}
            elif sql == eval_run.search.SEARCH_SQL:
                if state.read_failure:
                    raise OperationalError(state.backend_secret)
                project, user = params[1:3]
                evidence_queries.append((project, user))
                candidates = [doc for doc in state.documents if doc.project_id == project]
                if not state.return_all:
                    candidates = candidates[:1]
                cursor.fetchall.return_value = [] if state.empty else [{
                    "doc_id": doc.doc_id, "project_id": doc.project_id, "title": doc.title,
                    "source": doc.source, "document_version": 1, "chunk_id": UUID(int=index + 1),
                    "position": 0, "start_char": 0, "end_char": len(doc.body),
                    "text_hash": doc.content_hash, "text": doc.body, "source_matches": True,
                    "distance": 0.1 + 0.02 * index} for index, doc in enumerate(candidates)]
            else:
                raise AssertionError("Unexpected SQL")
        cursor.execute.side_effect = execute
        connections.append(connection)
        return connection

    connector = Mock(side_effect=connect)
    monkeypatch.setattr(database, "connect_database", connector)
    client = Mock()
    embed = client.with_options.return_value.embeddings.create
    generate = client.with_options.return_value.responses.create

    def embedding(**kwargs):
        assert all(connection.__exit__.call_count == 1 for connection in connections)
        events.append("embedding")
        return SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
                               data=[SimpleNamespace(index=0, embedding=VECTOR)],
                               usage=SimpleNamespace(prompt_tokens=count_tokens(kwargs["input"][0])))

    def generation(**kwargs):
        assert all(connection.__exit__.call_count == 1 for connection in connections)
        events.append("answer")
        return SimpleNamespace(id="resp_fake", model="fake-model", status="completed",
            output_text=json.dumps({"status": "answered", "claims": [{"text": "A simulated claim.", "source_ids": ["S1"]}]}),
            usage=SimpleNamespace(input_tokens=600, output_tokens=40),
            output=[SimpleNamespace(type="message", role="assistant", status="completed",
                                    content=[SimpleNamespace(type="output_text")])])

    embed.side_effect, generate.side_effect = embedding, generation
    return SimpleNamespace(client=client, embed=embed, generate=generate, state=state,
                           connector=connector, events=events, connections=connections,
                           evidence_queries=evidence_queries, tmp_path=tmp_path)


def run(flow, ids=None, **options):
    return eval_run.run_evaluation(**{
        "case_ids": ["RAG-01"] if ids is None else ids, "allow_provider": True,
        "max_requests": 100, "max_input_tokens": 100000, "max_output_tokens": 100000,
        "client": flow.client, "model": "fake-model", "evidence_kind": "mocked", **options})


def saved(result, case_id):
    return json.loads((Path(result["directory"]) / "cases" / f"{case_id}.json").read_text(encoding="utf-8"))


def test_default_cli_plan_reads_no_credentials_database_or_provider(monkeypatch, capsys):
    forbidden = Mock(side_effect=AssertionError("Offline only"))
    monkeypatch.setattr(database, "connect_database", forbidden)
    monkeypatch.setattr(provider, "load_settings", forbidden)
    monkeypatch.setattr(provider, "create_client", forbidden)
    assert eval_run.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["case_count"] == 30 and result["unique_question_texts"] == 9
    assert result["database_calls"] == result["model_calls"] == 0
    forbidden.assert_not_called()


def test_execute_requires_opt_in_and_positive_limits_before_any_work(flow):
    with pytest.raises(PermissionError):
        eval_run.run_evaluation()
    with pytest.raises(ValueError):
        eval_run.run_evaluation(allow_provider=True)
    flow.connector.assert_not_called()
    flow.embed.assert_not_called()


def test_one_case_saves_evidence_without_gold_in_model_input_and_keeps_fixed_denominators(flow):
    result = run(flow)
    receipt = saved(result, "RAG-01")["evidence"]
    assert receipt["execution"] == "completed"
    assert receipt["execution_details"]["embedding_requests"] == receipt["execution_details"]["answer_requests"] == 1
    assert result["execution"]["budget"]["requests"] == 2
    assert result["review_summary"]["pending_cases"] == 29
    assert result["review_summary"]["correct_outcomes"]["total"] == 30
    assert result["review_summary"]["gate2"] == "not_claimed"
    user = json.loads(flow.generate.call_args.kwargs["input"][1]["content"])
    assert set(user) == {"project_id", "question", "sources"}
    assert user["question"] == "What is the UAT sign-off date?"
    assert "expected_fact" not in user and "expected_source" not in user
    assert all(connection.read_only is True for connection in flow.connections)
    assert receipt["generation"]["answer"]["claims"][0]["citations"][0]["hit"]["text"] == user["sources"][0]["text"]


def test_repeated_question_reuses_embedding_but_reads_each_project_fresh(flow):
    result = run(flow, ["RAG-01", "RAG-05"])
    flow.embed.assert_called_once()
    assert flow.generate.call_count == 2
    assert flow.evidence_queries == [("ALPHA", "linh"), ("BETA", "minh")]
    receipt = saved(result, "RAG-05")["evidence"]
    assert receipt["execution_details"]["query_embedding_reused"] is True
    assert receipt["execution_details"]["embedding_input_tokens"] == 0
    assert receipt["retrieval"]["hits"][0]["project_id"] == "BETA"
    assert result["execution"]["budget"]["requests"] == 3


def test_saved_compatible_query_cache_reuses_vector_in_a_new_run(flow):
    first = run(flow)
    cache_path = Path(first["directory"]) / "query_embeddings.json"
    flow.embed.reset_mock()
    second = run(flow, query_cache=cache_path)
    flow.embed.assert_not_called()
    assert saved(second, "RAG-01")["evidence"]["execution_details"]["query_embedding_reused"] is True


def test_budget_can_stop_between_embedding_and_answer_without_losing_vector_or_passages(flow):
    result = run(flow, max_requests=1)
    assert result["execution"]["stopped"] == "request_limit"
    receipt = saved(result, "RAG-01")["evidence"]
    assert receipt["execution"] == "failed" and receipt["prompt"]["sources"]
    assert receipt["execution_details"]["stage"] == "answer_generation"
    assert (Path(result["directory"]) / "query_embeddings.json").exists()
    flow.generate.assert_not_called()


@pytest.mark.parametrize("options,reason", [({"max_input_tokens": 1}, "input_token_limit"),
                                           ({"max_output_tokens": 1}, "output_token_limit")])
def test_run_limits_block_the_next_request_before_calling_provider(flow, options, reason):
    result = run(flow, **options)
    assert result["execution"]["stopped"] == reason
    flow.generate.assert_not_called()


def test_unknown_usage_stops_later_calls_and_stays_unknown_in_evidence(flow):
    flow.embed.side_effect = lambda **kwargs: SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
        data=[SimpleNamespace(index=0, embedding=VECTOR)], usage=None)
    result = run(flow, ["RAG-01", "RAG-02"])
    assert result["execution"]["stopped"] == "usage_unknown"
    assert saved(result, "RAG-01")["evidence"]["execution_details"]["embedding_input_tokens"] is None
    assert saved(result, "RAG-02")["evidence"] is None
    flow.generate.assert_not_called()


def test_unknown_provider_failure_is_retained_and_stops_batch_without_retry(flow):
    flow.generate.side_effect = OpenAIError("fake private provider message")
    result = run(flow, ["RAG-01", "RAG-02"])
    receipt = saved(result, "RAG-01")["evidence"]
    assert receipt["failure"]["reason"] == "provider_error"
    assert receipt["failure"]["usage"]["input_tokens"] is None
    assert result["execution"]["stopped"] == "usage_unknown"
    assert "fake private provider" not in json.dumps(receipt)
    flow.generate.assert_called_once()


def test_known_invalid_answer_is_saved_and_next_case_can_still_run(flow):
    good = flow.generate.side_effect
    count = 0
    def respond(**kwargs):
        nonlocal count
        count += 1
        response = good(**kwargs)
        if count == 1:
            response.output_text = '{"status":"answered","claims":[]}'
        return response
    flow.generate.side_effect = respond
    result = run(flow, ["RAG-01", "RAG-02"])
    assert saved(result, "RAG-01")["evidence"]["failure"]["reason"] == "invalid_answer"
    assert saved(result, "RAG-02")["evidence"]["execution"] == "completed"
    assert result["execution"]["status"] == "finished"
    assert flow.generate.call_count == 2


def test_backend_failure_after_embedding_preserves_cached_vector_and_safe_error(flow):
    flow.state.read_failure = True
    result = run(flow)
    assert result["execution"]["stopped"] == "backend_or_preparation_failure"
    assert saved(result, "RAG-01")["evidence"]["failure"]["type"] == "OperationalError"
    assert "private-database-detail" not in (Path(result["directory"]) / "cases/RAG-01.json").read_text()
    assert len(eval_run.load_query_cache(Path(result["directory"]) / "query_embeddings.json")) == 1


def test_unauthorized_cases_are_both_attempted_without_model_calls(flow):
    result = run(flow, ["RAG-29", "RAG-30"])
    assert saved(result, "RAG-29")["evidence"]["execution"] == "denied"
    assert saved(result, "RAG-30")["evidence"]["execution"] == "denied"
    assert result["execution"]["budget"]["requests"] == 0
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


def test_final_access_change_keeps_generated_evidence_as_a_failed_attempt(flow):
    flow.state.late_denial = True
    result = run(flow)
    receipt = saved(result, "RAG-01")["evidence"]
    assert receipt["execution"] == "denied" and receipt["generation"]["answer"]["claims"]
    assert receipt["execution_details"]["stage"] == "return_access"
    assert result["review_summary"]["correct_outcomes"]["correct"] == 0


def test_fixture_membership_drift_aborts_before_provider_calls(flow):
    flow.state.members.append({"user_id": "linh", "project_id": "BETA", "is_active": True})
    result = run(flow)
    assert result["execution"]["error_reason"] == "membership_mismatch"
    assert result["review_summary"]["pending_cases"] == 30
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


@pytest.mark.parametrize("change", ["body", "extra", "missing", "chunks"])
def test_corpus_drift_aborts_before_spending(flow, change):
    if change == "body":
        flow.state.corpus[0]["body"] += "untracked edit"
    elif change == "extra":
        flow.state.corpus.append({**flow.state.corpus[0], "doc_id": "EXTRA"})
    elif change == "missing":
        flow.state.corpus.pop(0)
    else:
        flow.state.corpus[0]["chunk_count"] = 0
    result = run(flow)
    assert result["execution"]["stage"] == "preflight"
    assert result["execution"]["status"] == "stopped"
    flow.embed.assert_not_called()
    flow.generate.assert_not_called()


@pytest.mark.parametrize("change", ["model", "dimensions", "text_hash", "vector"])
def test_incompatible_or_corrupt_cache_rejects_before_database_work(flow, change):
    question = "What is the UAT sign-off date?"
    payload = {"model": embeddings.EMBEDDING_MODEL, "dimensions": 1536,
               "entries": [{"question": question, "text_hash": hash_text(question), "vector": VECTOR}]}
    if change == "model":
        payload["model"] = "other-model"
    elif change == "dimensions":
        payload["dimensions"] = 3
    elif change == "text_hash":
        payload["entries"][0]["text_hash"] = "a" * 64
    else:
        payload["entries"][0]["vector"] = [0.0] * 1536
    path = flow.tmp_path / "cache.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        run(flow, query_cache=path)
    flow.connector.assert_not_called()


def test_empty_retrieval_uses_no_answer_request(flow):
    flow.state.empty = True
    result = run(flow)
    assert saved(result, "RAG-01")["evidence"]["generation"]["requests"] == 0
    flow.generate.assert_not_called()


def test_reported_usage_above_estimate_stops_further_requests(flow):
    good = flow.generate.side_effect
    def respond(**kwargs):
        response = good(**kwargs)
        response.usage.input_tokens = 100001
        return response
    flow.generate.side_effect = respond
    result = run(flow, ["RAG-01", "RAG-02"])
    assert result["execution"]["stopped"] == "reported_usage_exceeded_limit"
    assert saved(result, "RAG-02")["evidence"] is None
    flow.generate.assert_called_once()
