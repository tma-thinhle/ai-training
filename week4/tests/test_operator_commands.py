"""Operator boundaries: no live database, credentials or provider calls."""

from dataclasses import replace
import json
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from week4 import admin, run
from week4.infra import database, provider
from week4.ingestion import pipeline
from week4.auth import hash_token
from week4.ingestion.documents import PROJECT_ROOT, load_documents


@pytest.fixture
def connection(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False
    connector = Mock(return_value=connection)
    monkeypatch.setattr(database, "connect_database", connector)
    return connection, connection.cursor.return_value.__enter__.return_value, connector


def test_course_json_preserves_canonical_ids_projects_titles_and_text():
    manifest = json.loads((PROJECT_ROOT / "data/documents/manifest.json").read_text(encoding="utf-8"))
    documents = load_documents(run.DEFAULT_INPUT)
    assert len(documents) == len(manifest) == 15
    for doc, original in zip(documents, manifest, strict=True):
        assert (doc.doc_id, doc.project_id, doc.title) == tuple(original[key] for key in ("doc_id", "project_id", "title"))
        assert doc.body == (PROJECT_ROOT / original["path"]).read_text(encoding="utf-8")
    gold = json.loads((PROJECT_ROOT / "data/evaluation/rag_gold.json").read_text(encoding="utf-8"))
    ids = {doc.doc_id for doc in documents}
    assert all(row["expected_source"] in ids for row in gold if row["type"] == "answerable")


def test_preview_is_offline_and_project_scoped(monkeypatch, capsys):
    connect = Mock(side_effect=AssertionError("No database in preview"))
    provider = Mock(side_effect=AssertionError("No provider in preview"))
    monkeypatch.setattr(database, "connect_database", connect)
    monkeypatch.setattr(run, "create_provider_client", provider)
    assert run.main(["preview", "--project", "ALPHA"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(result["documents"]) == 5
    assert result["cold_cache_input_tokens"] > 0
    assert result["provider_requests"] == result["database_calls"] == 0
    connect.assert_not_called()
    provider.assert_not_called()


def test_preview_deduplicates_exact_chunk_text():
    doc = load_documents(run.DEFAULT_INPUT)[0]
    result = run.preview([doc, replace(doc, doc_id="COPY")])
    assert result["total_chunks"] == 2
    assert result["unique_texts"] == 1


def test_initialize_refuses_missing_pgvector_and_does_not_apply_schema(connection):
    _, cursor, _ = connection
    cursor.fetchone.return_value = (False,)
    with pytest.raises(ValueError, match="pgvector"):
        admin.initialize_database()
    assert cursor.execute.call_count == 1


def test_initialize_applies_schema_in_connection_transaction(connection):
    conn, cursor, _ = connection
    cursor.fetchone.return_value = (True,)
    admin.initialize_database()
    assert cursor.execute.call_count == 2
    sql = cursor.execute.call_args.args[0]
    assert "CREATE TABLE IF NOT EXISTS week4.documents" in sql
    assert "DROP " not in sql and "TRUNCATE " not in sql
    conn.__exit__.assert_called_once_with(None, None, None)


def test_demo_seed_only_adds_fixed_memberships_without_reactivation(connection):
    _, cursor, _ = connection
    admin.seed_demo()
    calls = cursor.execute.call_args_list
    assert len(calls) == 9
    assert all("ON CONFLICT DO NOTHING" in call.args[0] for call in calls)
    assert [call.args[1] for call in calls[2::3]] == list(admin.DEMO_MEMBERSHIPS)


def test_issue_token_stores_only_hash_in_database_and_returns_no_raw_token(connection, monkeypatch, tmp_path):
    _, cursor, _ = connection
    cursor.fetchone.return_value = (1,)
    monkeypatch.setattr(admin, "WEEK4_ROOT", tmp_path)
    result = admin.issue_token("linh")
    token_file = Path(result["token_file"])
    secret = token_file.read_text(encoding="utf-8").strip().split("=", 1)[1]
    assert result["token_hash"] == hash_token(secret)
    assert secret not in json.dumps(result)
    sql, params = cursor.execute.call_args.args
    assert "INSERT INTO week4.access_tokens" in sql
    assert params[0] == hash_token(secret) and params[1] == "linh"
    assert secret not in str(cursor.execute.call_args_list)


def test_issue_token_refuses_inactive_user_without_creating_secret(connection, monkeypatch, tmp_path):
    _, cursor, _ = connection
    cursor.fetchone.return_value = None
    monkeypatch.setattr(admin, "WEEK4_ROOT", tmp_path)
    with pytest.raises(ValueError, match="inactive"):
        admin.issue_token("linh")
    assert not list((tmp_path / ".secrets").glob("*.env"))


def test_issue_token_removes_its_file_if_commit_fails(connection, monkeypatch, tmp_path):
    conn, cursor, _ = connection
    cursor.fetchone.return_value = (1,)
    conn.__exit__.side_effect = RuntimeError("private database detail")
    monkeypatch.setattr(admin, "WEEK4_ROOT", tmp_path)
    with pytest.raises(RuntimeError):
        admin.issue_token("linh")
    assert not list((tmp_path / ".secrets").glob("*.env"))


def test_issue_token_never_overwrites_existing_file(connection, monkeypatch, tmp_path):
    _, cursor, _ = connection
    cursor.fetchone.return_value = (1,)
    monkeypatch.setattr(admin, "WEEK4_ROOT", tmp_path)
    monkeypatch.setattr(admin, "uuid4", lambda: Mock(hex="existing"))
    secret_path = tmp_path / ".secrets/token-existing.env"
    secret_path.parent.mkdir()
    secret_path.write_text("existing secret", encoding="utf-8")
    with pytest.raises(FileExistsError):
        admin.issue_token("linh")
    assert secret_path.read_text(encoding="utf-8") == "existing secret"


def test_revoke_uses_hash_and_bound_query(connection):
    _, cursor, _ = connection
    cursor.rowcount = 1
    assert admin.revoke_token("a" * 64)
    assert cursor.execute.call_args.args[1] == ("a" * 64,)
    with pytest.raises(ValueError):
        admin.revoke_token("not-a-hash")


@pytest.fixture
def job(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RUNS_ROOT", tmp_path / "runs")
    documents = run.select_documents(run.DEFAULT_INPUT, "ALPHA")
    worker = Mock(side_effect=lambda doc, **kwargs: pipeline.IngestionReport(doc.doc_id, status="unchanged", stage="done"))
    monkeypatch.setattr(pipeline, "ingest_document", worker)
    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.setattr(run, "create_provider_client", factory)
    return documents, worker, factory, client


def read_rows(summary):
    return [json.loads(line) for line in (Path(summary["run_directory"]) / "documents.jsonl").read_text().splitlines()]


def test_cache_only_run_never_constructs_provider_and_records_all_results(job):
    documents, worker, factory, _ = job
    result = run.ingest_file(run.DEFAULT_INPUT, project="ALPHA")
    assert result["outcomes"] == {"unchanged": 5}
    assert result["stopped"] is None
    assert [row["doc_id"] for row in read_rows(result)] == [doc.doc_id for doc in documents]
    factory.assert_not_called()
    assert all(call.kwargs["client"] is None and call.kwargs["max_new_texts"] == 0 for call in worker.call_args_list)


@pytest.mark.parametrize("options", [dict(max_new_texts=1), dict(allow_provider=True),
                                    dict(allow_provider=True, max_input_tokens=10), dict(max_input_tokens=-1)])
def test_invalid_spending_options_fail_before_pipeline_or_client(job, options):
    _, worker, factory, _ = job
    with pytest.raises(ValueError):
        run.ingest_file(run.DEFAULT_INPUT, project="ALPHA", **options)
    worker.assert_not_called()
    factory.assert_not_called()


def test_file_budget_is_reduced_across_documents_and_client_is_closed(job):
    _, worker, factory, client = job
    worker.side_effect = lambda doc, **kwargs: pipeline.IngestionReport(
        doc.doc_id, status="created", stage="done", generated_vectors=1,
        requests=1, planned_input_tokens=10, input_tokens=12, known_input_tokens=12)
    result = run.ingest_file(run.DEFAULT_INPUT, project="ALPHA", allow_provider=True,
                             max_new_texts=5, max_input_tokens=60)
    assert [(call.kwargs["max_new_texts"], call.kwargs["max_input_tokens"])
            for call in worker.call_args_list] == [(5, 60), (4, 48), (3, 36), (2, 24), (1, 12)]
    assert result["remaining_new_texts"] == result["remaining_input_tokens"] == 0
    factory.assert_called_once()
    client.close.assert_called_once()


def test_unknown_usage_stops_later_documents(job):
    _, worker, _, _ = job
    worker.side_effect = lambda doc, **kwargs: pipeline.IngestionReport(
        doc.doc_id, status="created", input_tokens=None, requests=1, planned_input_tokens=10)
    result = run.ingest_file(run.DEFAULT_INPUT, project="ALPHA", allow_provider=True,
                             max_new_texts=5, max_input_tokens=60)
    assert result["stopped"] == "provider_usage_unknown"
    assert result["outcomes"] == {"created": 1, "not_run": 4}
    worker.assert_called_once()


def test_failed_case_and_prepared_vectors_are_retained_without_retry(job):
    documents, worker, _, _ = job
    chunk = run.chunk_text(documents[0].body)[0]
    report = pipeline.IngestionReport(documents[0].doc_id, status="failed", stage="save",
                                      error_type="DocumentConflictError", generated_vectors=1,
                                      requests=1, planned_input_tokens=10, input_tokens=10, known_input_tokens=10)
    worker.side_effect = pipeline.IngestionFailure(report, {chunk.text_hash: [1.0] + [0.0] * 1535})
    result = run.ingest_file(run.DEFAULT_INPUT, project="ALPHA", allow_provider=True,
                             max_new_texts=5, max_input_tokens=60)
    rows = read_rows(result)
    assert result["outcomes"] == {"failed": 1, "not_run": 4}
    assert rows[0]["stage"] == "save" and rows[0]["error_type"] == "DocumentConflictError"
    artifact = json.loads((Path(result["run_directory"]) / "prepared_vectors.json").read_text())
    assert artifact["embeddings"][0]["text"] == chunk.text
    assert artifact["embeddings"][0]["text_hash"] == chunk.text_hash
    worker.assert_called_once()


def test_cli_does_not_print_private_backend_errors(connection, capsys):
    conn, _, connector = connection
    connector.side_effect = RuntimeError("postgres://secret:password@host")
    assert run.main(["seed-demo"]) == 1
    output = capsys.readouterr().out
    assert json.loads(output)["error_type"] == "RuntimeError"
    assert "password" not in output and "postgres" not in output


def test_provider_factory_uses_literal_fallback_without_network(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config = Mock(return_value={"OPENAI_API_KEY": "dummy-${literal}"})
    monkeypatch.setattr(provider, "dotenv_values", config)
    constructor = Mock()
    monkeypatch.setattr(provider, "OpenAI", constructor)
    run.create_provider_client()
    config.assert_called_once_with(provider.CONFIG_PATH, interpolate=False)
    constructor.assert_called_once_with(api_key="dummy-${literal}", max_retries=0, timeout=30)


def test_explicit_blank_provider_key_does_not_use_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    config = Mock(side_effect=AssertionError("Do not read fallback"))
    monkeypatch.setattr(provider, "dotenv_values", config)
    with pytest.raises(ValueError):
        run.create_provider_client()


def test_service_settings_process_values_override_literal_file_values(monkeypatch):
    monkeypatch.setenv("WEEK4_ENABLE_MODEL_CALLS", "0")
    monkeypatch.setenv("WEEK4_ANSWER_MODEL", "")
    monkeypatch.setenv("WEEK4_ENABLE_RERANKER", "0")
    monkeypatch.delenv("WEEK4_RERANKER_MODEL_DIR", raising=False)
    monkeypatch.delenv("WEEK4_ENABLE_QUERY_REWRITE", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config = Mock(return_value={"WEEK4_ENABLE_MODEL_CALLS": "1", "WEEK4_ANSWER_MODEL": "file-model",
                                "OPENAI_API_KEY": "dummy-${literal}", "WEEK4_ENABLE_RERANKER": "1",
                                "WEEK4_RERANKER_MODEL_DIR": "local-model"})
    monkeypatch.setattr(provider, "dotenv_values", config)
    assert provider.load_settings() == {"WEEK4_ENABLE_MODEL_CALLS": "0", "WEEK4_ANSWER_MODEL": "",
                                         "OPENAI_API_KEY": "dummy-${literal}", "WEEK4_ENABLE_RERANKER": "0",
                                         "WEEK4_RERANKER_MODEL_DIR": "local-model", "WEEK4_ENABLE_QUERY_REWRITE": None}
    config.assert_called_once_with(provider.CONFIG_PATH, interpolate=False)


def test_retained_model_setting_is_reused_without_enabling_model_calls(monkeypatch):
    for name in ("WEEK4_ANSWER_MODEL", "OPENAI_MODEL", "WEEK4_ENABLE_MODEL_CALLS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(provider, "dotenv_values", Mock(return_value={"OPENAI_MODEL": "retained-model"}))
    settings = provider.load_settings()
    assert settings["WEEK4_ANSWER_MODEL"] == "retained-model"
    assert settings["WEEK4_ENABLE_MODEL_CALLS"] is None
