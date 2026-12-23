"""Check save orchestration with mocked cursors/transactions, not real SQL rollback."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

from psycopg import OperationalError
from psycopg.pq import TransactionStatus
import pytest

from week4.ingestion import storage
from week4.ingestion.chunking import chunk_text
from week4.ingestion.documents import Document, hash_text
from week4.ingestion.update_plan import ExistingChunk, plan_chunk_update

VECTOR = [1.0] + [0.0] * 1535


def make_case(old=("A", "A", "B", "D"), new=("A", "B", "A", "C"), expected_version=3):
    old_body = "".join(text + "\n\n" for text in old)
    body = "".join(text + "\n\n" for text in new)
    old_chunks = chunk_text(old_body, 2) if old else []
    new_chunks = chunk_text(body, 2)
    existing = [ExistingChunk(UUID(int=i + 1), "DOC-1", chunk.position,
                              chunk.text, chunk.text_hash) for i, chunk in enumerate(old_chunks)]
    plan = plan_chunk_update("DOC-1", existing, new_chunks)
    document = Document("DOC-1", "ALPHA", "Plan", body, "documents.json", hash_text(body))
    old_rows = [{"chunk_id": record.chunk_id, "doc_id": "DOC-1", "position": chunk.position,
                 "start_char": chunk.start_char, "end_char": chunk.end_char,
                 "text_hash": chunk.text_hash} for record, chunk in zip(existing, old_chunks)]
    texts = {chunk.text_hash: chunk.text for chunk in new_chunks}
    old_hashes = {chunk.text_hash for chunk in old_chunks}
    vectors = {key: list(VECTOR) for key in texts if key not in old_hashes}
    embedding_rows = [{"text_hash": key, "text": text} for key, text in texts.items()]
    connection = MagicMock()
    connection.info.transaction_status = TransactionStatus.IDLE
    transaction = connection.transaction.return_value
    transaction.__exit__.return_value = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {"version": 1 if expected_version is None else expected_version + 1}
    cursor.fetchall.side_effect = [old_rows, embedding_rows]

    def execute(sql, parameters):
        if sql == storage.DELETE_CHUNKS_SQL:
            cursor.rowcount = len(parameters[1])

    def executemany(sql, parameters):
        cursor.rowcount = len(parameters)

    cursor.execute.side_effect = execute
    cursor.executemany.side_effect = executemany
    return SimpleNamespace(document=document, plan=plan, vectors=vectors,
                           connection=connection, cursor=cursor, transaction=transaction,
                           old_rows=old_rows, embedding_rows=embedding_rows,
                           expected_version=expected_version)


def save(case, **overrides):
    arguments = {"allowed_project": "ALPHA", "expected_version": case.expected_version,
                 "max_tokens": 2} | overrides
    return storage.save_document(case.connection, case.document, case.plan, case.vectors, **arguments)


def assert_transaction_failed(case, error_type):
    assert case.transaction.__exit__.call_args.args[0] is error_type


def test_update_preserves_ids_and_writes_only_changed_chunk_rows():
    case = make_case()
    assert save(case) == 4
    first_call = case.cursor.execute.call_args_list[0]
    assert first_call.args[0] == storage.UPDATE_DOCUMENT_SQL
    assert first_call.args[1][-3:] == ("DOC-1", "ALPHA", 3)
    bulk_calls = {call.args[0]: call.args[1] for call in case.cursor.executemany.call_args_list}
    assert len(bulk_calls[storage.INSERT_EMBEDDING_SQL]) == 1
    assert bulk_calls[storage.INSERT_EMBEDDING_SQL][0][0] == hash_text("C\n\n")
    moves = bulk_calls[storage.UPDATE_CHUNK_SQL]
    assert [row[3] for row in moves] == [UUID(int=3), UUID(int=2)]
    assert all(row[4] == "DOC-1" for row in moves)
    assert len(bulk_calls[storage.INSERT_CHUNK_SQL]) == 1
    deletes = [call.args for call in case.cursor.execute.call_args_list
               if call.args[0] == storage.DELETE_CHUNKS_SQL]
    assert deletes == [(storage.DELETE_CHUNKS_SQL, ("DOC-1", [UUID(int=4)]))]
    case.transaction.__exit__.assert_called_once_with(None, None, None)
    case.connection.close.assert_not_called()


def test_metadata_only_update_does_not_rewrite_chunks_or_resend_cached_vectors():
    case = make_case(new=("A", "A", "B", "D"))
    case.document = replace(case.document, title="Renamed plan")
    assert save(case) == 4
    case.cursor.executemany.assert_not_called()
    assert not any(call.args[0] == storage.DELETE_CHUNKS_SQL for call in case.cursor.execute.call_args_list)


def test_create_requires_no_old_chunks_and_returns_version_one():
    case = make_case(old=(), new=("A", "B"), expected_version=None)
    assert save(case) == 1
    assert case.cursor.execute.call_args_list[0].args[0] == storage.CREATE_DOCUMENT_SQL
    bulk_calls = {call.args[0]: call.args[1] for call in case.cursor.executemany.call_args_list}
    assert len(bulk_calls[storage.INSERT_CHUNK_SQL]) == 2
    assert storage.UPDATE_CHUNK_SQL not in bulk_calls


@pytest.mark.parametrize("expected_version", [None, 3])
def test_create_collision_or_stale_version_stops_before_child_operations(expected_version):
    case = make_case(old=() if expected_version is None else ("A", "A", "B", "D"),
                     expected_version=expected_version)
    case.cursor.fetchone.return_value = None
    with pytest.raises(storage.DocumentConflictError):
        save(case)
    assert case.cursor.execute.call_count == 1
    case.cursor.executemany.assert_not_called()
    assert_transaction_failed(case, storage.DocumentConflictError)


def test_project_from_document_cannot_override_trusted_write_scope():
    case = make_case()
    case.document = replace(case.document, project_id="BETA")
    with pytest.raises(PermissionError):
        save(case)
    case.connection.transaction.assert_not_called()


def test_active_read_transaction_is_rejected_before_writing():
    case = make_case()
    case.connection.info.transaction_status = TransactionStatus.INTRANS
    with pytest.raises(ValueError, match="idle connection"):
        save(case)
    case.connection.transaction.assert_not_called()


def test_foreign_removed_id_cannot_delete_another_documents_chunk():
    case = make_case()
    case.plan = replace(case.plan, removed_ids=(UUID(int=999),))
    with pytest.raises(storage.DocumentConflictError):
        save(case)
    case.cursor.executemany.assert_not_called()
    assert not any(call.args[0] == storage.DELETE_CHUNKS_SQL for call in case.cursor.execute.call_args_list)
    assert_transaction_failed(case, storage.DocumentConflictError)


def test_unexpected_stored_chunk_prevents_a_partial_old_snapshot_from_being_saved():
    case = make_case()
    case.old_rows.append({**case.old_rows[0], "chunk_id": UUID(int=999)})
    with pytest.raises(storage.DocumentConflictError):
        save(case)
    case.cursor.executemany.assert_not_called()


def test_reused_id_cannot_change_its_text():
    case = make_case()
    case.old_rows[0]["text_hash"] = hash_text("different")
    with pytest.raises(storage.DocumentConflictError, match="text changed"):
        save(case)
    case.cursor.executemany.assert_not_called()


@pytest.mark.parametrize("failure", ["missing", "wrong_text"])
def test_missing_or_mismatched_embedding_stops_before_chunk_changes(failure):
    case = make_case()
    if failure == "missing":
        case.embedding_rows.pop()
    else:
        case.embedding_rows[0]["text"] = "different"
    with pytest.raises(ValueError, match="Required embeddings"):
        save(case)
    assert not any(call.args[0] == storage.DELETE_CHUNKS_SQL for call in case.cursor.execute.call_args_list)
    assert_transaction_failed(case, ValueError)


@pytest.mark.parametrize("stage", ["vector_insert", "chunk_insert"])
def test_mid_save_failure_leaves_transaction_context_with_an_error(stage):
    case = make_case()
    normal = case.cursor.executemany.side_effect

    def fail(sql, parameters):
        target = storage.INSERT_EMBEDDING_SQL if stage == "vector_insert" else storage.INSERT_CHUNK_SQL
        if sql == target:
            raise OperationalError("Simulated failure")
        normal(sql, parameters)

    case.cursor.executemany.side_effect = fail
    with pytest.raises(OperationalError):
        save(case)
    assert_transaction_failed(case, OperationalError)


@pytest.mark.parametrize("stage", ["delete", "move", "insert"])
def test_incomplete_chunk_changes_abort_the_save(stage):
    case = make_case()
    if stage == "delete":
        normal = case.cursor.execute.side_effect

        def incomplete(sql, parameters):
            normal(sql, parameters)
            if sql == storage.DELETE_CHUNKS_SQL:
                case.cursor.rowcount = 0

        case.cursor.execute.side_effect = incomplete
    else:
        normal = case.cursor.executemany.side_effect

        def incomplete(sql, parameters):
            normal(sql, parameters)
            target = storage.UPDATE_CHUNK_SQL if stage == "move" else storage.INSERT_CHUNK_SQL
            if sql == target:
                case.cursor.rowcount = 0

        case.cursor.executemany.side_effect = incomplete
    with pytest.raises(storage.DocumentConflictError):
        save(case)
    assert_transaction_failed(case, storage.DocumentConflictError)


def test_commit_failure_cannot_return_a_successful_version():
    case = make_case()
    case.transaction.__exit__.side_effect = OperationalError("Commit failed")
    with pytest.raises(OperationalError):
        save(case)


@pytest.mark.parametrize("failure", ["body_hash", "source_range", "source_gap", "extra_vector", "bad_vector"])
def test_invalid_preparation_is_rejected_before_a_transaction(failure):
    case = make_case()
    if failure == "body_hash":
        case.document = replace(case.document, content_hash="wrong")
    elif failure == "source_range":
        first = case.plan.chunks[0]
        changed = replace(first, chunk=replace(first.chunk, end_char=999))
        case.plan = replace(case.plan, chunks=(changed, *case.plan.chunks[1:]))
    elif failure == "source_gap":
        last = case.plan.chunks[-1]
        changed = replace(last, chunk=replace(last.chunk, position=0))
        case.plan = replace(case.plan, chunks=(changed,))
    elif failure == "extra_vector":
        case.vectors[hash_text("unrelated")] = list(VECTOR)
    else:
        case.vectors[hash_text("C\n\n")] = [0.0] * 1536
    with pytest.raises(ValueError):
        save(case)
    case.connection.transaction.assert_not_called()
