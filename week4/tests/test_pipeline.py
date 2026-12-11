"""Run real ingestion helpers with scripted database rows and a fake provider."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import UUID

from openai import OpenAIError
from psycopg import OperationalError
from psycopg.pq import TransactionStatus
import pytest

from week4.infra import database, embeddings
from week4.ingestion import pipeline, storage
from week4.ingestion.chunking import chunk_text, chunking_hash, count_tokens
from week4.ingestion.documents import Document, hash_text

VECTOR = [1.0] + [0.0] * 1535


def scenario(monkeypatch, *, old=("A", "A", "B", "D"), new=("A", "B", "A", "C")):
    old_body = "".join(text + "\n\n" for text in old)
    body = "".join(text + "\n\n" for text in new)
    old_chunks = chunk_text(old_body, 2) if old else []
    new_chunks = chunk_text(body, 2)
    document = Document("DOC-1", "ALPHA", "Plan", body, "documents.json", hash_text(body))
    events, connections, cursors = [], [], []
    for name in ("read", "cache", "save"):
        connection = MagicMock()
        connection.info.transaction_status = TransactionStatus.IDLE
        connection.__enter__.return_value = connection
        connection.__exit__.side_effect = lambda *args, label=name: events.append(label + "_closed") or False
        connection.transaction.return_value.__exit__.return_value = False
        connections.append(connection)
        cursors.append(connection.cursor.return_value.__enter__.return_value)
    read, cache, save = cursors
    old_rows = [{"chunk_id": UUID(int=i + 1), "doc_id": "DOC-1", "position": c.position,
                 "start_char": c.start_char, "end_char": c.end_char,
                 "text_hash": c.text_hash, "text": c.text} for i, c in enumerate(old_chunks)]
    old_document = {"doc_id": "DOC-1", "project_id": "ALPHA", "title": "Plan",
                    "source": "documents.json", "body": old_body, "content_hash": hash_text(old_body),
                    "chunking_hash": chunking_hash(2), "version": 3}
    if old:
        read.fetchone.return_value = old_document
        read.fetchall.return_value = old_rows
    else:
        read.fetchone.side_effect = [None, None]
    needed = {c.text_hash: c.text for c in new_chunks}
    old_texts = {c.text_hash: c.text for c in old_chunks}
    cache.fetchall.return_value = [{"text_hash": key, "text": text, "embedding": list(VECTOR)}
                                  for key, text in needed.items() if key in old_texts]
    save.fetchone.return_value = {"version": 4 if old else 1}
    save.fetchall.side_effect = [old_rows, [{"text_hash": key, "text": text}
                                          for key, text in needed.items()]]

    def execute(sql, parameters):
        if sql == storage.DELETE_CHUNKS_SQL:
            save.rowcount = len(parameters[1])

    save.execute.side_effect = execute
    save.executemany.side_effect = lambda sql, parameters: setattr(save, "rowcount", len(parameters))
    connector = Mock(side_effect=connections)
    monkeypatch.setattr(database, "connect_database", connector)
    client = Mock()
    create = client.with_options.return_value.embeddings.create

    def respond(**kwargs):
        assert "read_closed" in events and "cache_closed" in events
        assert "save_closed" not in events
        events.append("provider")
        return SimpleNamespace(
            model=embeddings.EMBEDDING_MODEL,
            data=[SimpleNamespace(index=i, embedding=list(VECTOR))
                  for i in reversed(range(len(kwargs["input"])))],
            usage=SimpleNamespace(prompt_tokens=sum(count_tokens(text) for text in kwargs["input"])),
        )

    create.side_effect = respond
    return SimpleNamespace(document=document, connector=connector, client=client, create=create,
                           cursors=cursors, events=events, old_document=old_document, connections=connections)


def run(case, **limits):
    return pipeline.ingest_document(case.document, allowed_project="ALPHA", client=case.client,
                                    max_tokens=2, **limits)


def test_changed_document_runs_real_helpers_and_saves_after_reads_close(monkeypatch):
    case = scenario(monkeypatch)
    report = run(case, max_new_texts=1, max_input_tokens=2)
    assert (report.status, report.version, report.stage) == ("updated", 4, "done")
    assert (report.chunk_count, report.reused_chunks, report.new_chunks, report.removed_chunks) == (4, 3, 1, 1)
    assert (report.reused_vectors, report.missing_vectors, report.generated_vectors) == (2, 1, 1)
    assert report.requests == 1 and report.input_tokens == report.known_input_tokens == 2
    assert case.events == ["read_closed", "cache_closed", "provider", "save_closed"]
    assert case.create.call_args.kwargs["input"] == ["C\n\n"]


def test_unchanged_document_stops_after_snapshot(monkeypatch):
    case = scenario(monkeypatch, new=("A", "A", "B", "D"))
    report = run(case)
    assert (report.status, report.version, report.requests) == ("unchanged", 3, 0)
    assert case.connector.call_count == 1
    case.create.assert_not_called()


def test_saved_vectors_fill_missing_text_without_any_provider_budget_or_request(monkeypatch):
    case = scenario(monkeypatch, old=("A", "B"), new=("A", "C"))
    report = run(case, saved_vectors={hash_text("C\n\n"): VECTOR})
    assert report.status == "updated" and report.version == 4
    assert report.file_reused_vectors == 1 and report.reused_vectors == 1
    assert report.missing_vectors == report.generated_vectors == report.requests == 0
    assert report.planned_input_tokens == report.input_tokens == 0
    case.create.assert_not_called()


def test_bad_saved_vector_stops_before_provider_or_save(monkeypatch):
    case = scenario(monkeypatch, old=("A", "B"), new=("A", "C"))
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, saved_vectors={hash_text("C\n\n"): [1.0]})
    assert caught.value.report.error_type == "ValueError"
    assert case.connector.call_count == 2
    case.create.assert_not_called()


def test_metadata_only_update_needs_no_provider_or_chunk_writes(monkeypatch):
    case = scenario(monkeypatch, new=("A", "A", "B", "D"))
    case.document = replace(case.document, title="Renamed")
    report = run(case)
    assert report.status == "updated" and report.generated_vectors == report.requests == 0
    assert report.reused_chunks == 4
    case.create.assert_not_called()
    case.cursors[2].executemany.assert_not_called()


def test_default_limits_block_missing_work_before_provider_or_save(monkeypatch):
    case = scenario(monkeypatch)
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case)
    report = caught.value.report
    assert (report.stage, report.error_type) == ("embedding_budget", "PermissionError")
    assert report.missing_vectors == 1 and report.planned_input_tokens == 2
    assert report.requests == 0 and case.connector.call_count == 2
    case.create.assert_not_called()


def test_wrong_project_stops_before_any_connection(monkeypatch):
    case = scenario(monkeypatch)
    case.document = replace(case.document, project_id="BETA")
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case)
    assert caught.value.report.error_type == "PermissionError"
    case.connector.assert_not_called()
    case.create.assert_not_called()


def test_unavailable_cache_is_not_a_reason_to_generate_all_vectors(monkeypatch):
    case = scenario(monkeypatch)
    case.cursors[1].execute.side_effect = OperationalError("private-connection-detail")
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, max_new_texts=10, max_input_tokens=100)
    assert caught.value.report.stage == "embedding_lookup"
    assert "private-connection-detail" not in str(caught.value)
    assert case.connector.call_count == 2
    case.create.assert_not_called()


def test_stale_save_preserves_generated_vectors_and_usage_without_retry(monkeypatch):
    case = scenario(monkeypatch)
    case.cursors[2].fetchone.return_value = None
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, max_new_texts=1, max_input_tokens=2)
    failure = caught.value
    assert failure.report.stage == "save" and failure.report.error_type == "DocumentConflictError"
    assert failure.report.version == 3 and failure.report.input_tokens == 2
    assert set(failure.prepared_vectors) == {hash_text("C\n\n")}
    assert failure.report.requests == case.create.call_count == 1


def test_new_document_can_be_created_through_the_connected_flow(monkeypatch):
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    report = run(case, max_new_texts=2, max_input_tokens=4)
    assert (report.status, report.version, report.new_chunks) == ("created", 1, 2)
    assert report.generated_vectors == 2 and report.requests == 1


def test_total_budget_is_checked_before_the_first_of_multiple_batches(monkeypatch):
    monkeypatch.setattr(embeddings, "MAX_BATCH_TEXTS", 1)
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, max_new_texts=1, max_input_tokens=4)
    assert caught.value.report.stage == "embedding_budget"
    case.create.assert_not_called()


def test_work_is_split_into_bounded_batches_without_resetting_document_budget(monkeypatch):
    monkeypatch.setattr(embeddings, "MAX_BATCH_TEXTS", 1)
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    report = run(case, max_new_texts=2, max_input_tokens=4)
    assert report.requests == 2 and report.input_tokens == 4
    assert [call.kwargs["input"] for call in case.create.call_args_list] == [["A\n\n"], ["B\n\n"]]


def test_later_batch_failure_retains_earlier_vectors_and_known_usage(monkeypatch):
    monkeypatch.setattr(embeddings, "MAX_BATCH_TEXTS", 1)
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    respond = case.create.side_effect

    def fail_second(**kwargs):
        if kwargs["input"] == ["B\n\n"]:
            raise OpenAIError("private-provider-detail")
        return respond(**kwargs)

    case.create.side_effect = fail_second
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, max_new_texts=2, max_input_tokens=4)
    failure = caught.value
    assert failure.report.stage == "embedding_request" and failure.report.requests == 2
    assert failure.report.input_tokens is None and failure.report.known_input_tokens == 2
    assert set(failure.prepared_vectors) == {hash_text("A\n\n")}
    assert case.connector.call_count == 2
    assert "private-provider-detail" not in str(failure)


def test_cached_vectors_allow_a_new_document_without_any_enabled_provider_work(monkeypatch):
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    case.cursors[1].fetchall.return_value = [
        {"text_hash": hash_text(text), "text": text, "embedding": list(VECTOR)}
        for text in ("A\n\n", "B\n\n")
    ]
    report = pipeline.ingest_document(case.document, allowed_project="ALPHA", max_tokens=2)
    assert report.status == "created" and report.reused_vectors == 2
    assert report.requests == report.generated_vectors == report.missing_vectors == 0
    case.create.assert_not_called()


def test_missing_client_fails_before_any_provider_or_save_attempt(monkeypatch):
    case = scenario(monkeypatch)
    with pytest.raises(pipeline.IngestionFailure) as caught:
        pipeline.ingest_document(case.document, allowed_project="ALPHA", max_tokens=2,
                                 max_new_texts=1, max_input_tokens=2)
    assert caught.value.report.stage == "embedding_budget"
    assert caught.value.report.requests == 0 and case.connector.call_count == 2
    case.create.assert_not_called()


def test_known_usage_survives_an_unknown_usage_batch(monkeypatch):
    monkeypatch.setattr(embeddings, "MAX_BATCH_TEXTS", 1)
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    respond = case.create.side_effect

    def first_unknown(**kwargs):
        response = respond(**kwargs)
        if kwargs["input"] == ["A\n\n"]:
            response.usage = None
        return response

    case.create.side_effect = first_unknown
    report = run(case, max_new_texts=2, max_input_tokens=4)
    assert report.status == "created" and report.requests == 2
    assert report.input_tokens is None and report.known_input_tokens == 2


def test_unexpected_reported_usage_stops_following_requests_and_retains_the_vector(monkeypatch):
    monkeypatch.setattr(embeddings, "MAX_BATCH_TEXTS", 1)
    case = scenario(monkeypatch, old=(), new=("A", "B"))
    respond = case.create.side_effect

    def higher_usage(**kwargs):
        response = respond(**kwargs)
        response.usage.prompt_tokens = 5
        return response

    case.create.side_effect = higher_usage
    with pytest.raises(pipeline.IngestionFailure) as caught:
        run(case, max_new_texts=2, max_input_tokens=4)
    failure = caught.value
    assert failure.report.error_type == "PermissionError"
    assert failure.report.input_tokens == 5 and case.create.call_count == 1
    assert set(failure.prepared_vectors) == {hash_text("A\n\n")}
    assert case.connector.call_count == 2
