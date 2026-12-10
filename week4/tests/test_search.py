"""Real retrieval helpers with fake vectors and scripted SQL results, not live SQL."""

from dataclasses import asdict
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import UUID

from openai import OpenAIError
from psycopg import OperationalError
import pytest

from week4.infra import database, embeddings
from week4.rag import search
from week4.ingestion.chunking import count_tokens
from week4.ingestion.documents import PROJECT_ROOT, hash_text, load_documents

QUESTION = "What is ALPHA's planned release date?"
VECTOR = [1.0] + [0.0] * 1535


def source_row(**changes):
    doc = load_documents(PROJECT_ROOT / "data/week4/course_documents.json")[0]
    return {"doc_id": doc.doc_id, "project_id": doc.project_id, "title": doc.title,
            "source": doc.source, "document_version": 1, "chunk_id": UUID(int=1),
            "position": 0, "start_char": 0, "end_char": len(doc.body),
            "text_hash": hash_text(doc.body), "text": doc.body,
            "source_matches": True, "distance": 0.12, **changes}


def scripted_connection(*, allowed=True, rows=None):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {"allowed": allowed}
    cursor.fetchall.return_value = [source_row()] if rows is None else rows
    return connection, cursor


def find(connection, **changes):
    return search.search_project(connection, **{
        "user_id": "linh", "project_id": "ALPHA", "query_vector": VECTOR, **changes})


def test_search_retains_exact_passage_and_citation_metadata_without_returning_vector():
    connection, cursor = scripted_connection()
    hits = find(connection)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.doc_id == "REQ-01" and hit.project_id == "ALPHA"
    assert "Planned release: 2026-12-03." in hit.text
    assert (hit.start_char, hit.end_char, hit.document_version) == (0, 493, 1)
    assert hit.distance == 0.12
    assert "embedding" not in asdict(hit)
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_query_binds_scope_identity_vector_and_limit_instead_of_interpolating():
    connection, cursor = scripted_connection(rows=[])
    project = "ALPHA' OR true --"
    assert find(connection, project_id=project, top_k=3) == ()
    permission_call, search_call = cursor.execute.call_args_list
    assert permission_call.args[1] == ("linh", project)
    sql, params = search_call.args
    assert project not in sql
    assert json.loads(params[0]) == VECTOR
    assert params[1:] == (project, "linh", 3)
    # Static guard check only; PostgreSQL execution needs separate live tests.
    assert "WHERE d.project_id = %s" in sql and "m.user_id = %s" in sql
    assert sql.index("WHERE d.project_id") < sql.index("ORDER BY") < sql.index("LIMIT")


def test_denied_project_stops_before_reading_any_passages():
    connection, cursor = scripted_connection(allowed=False)
    with pytest.raises(PermissionError):
        find(connection)
    assert cursor.execute.call_count == 1
    cursor.fetchall.assert_not_called()


def test_wrong_project_row_rejects_whole_result_even_if_another_row_is_allowed():
    connection, _ = scripted_connection(rows=[source_row(), source_row(project_id="BETA", chunk_id=UUID(int=2))])
    with pytest.raises(PermissionError):
        find(connection)


@pytest.mark.parametrize("changes", [
    {"text": "Invented release date."}, {"source_matches": False},
    {"text_hash": "a" * 64}, {"start_char": -1}, {"end_char": 999},
    {"document_version": 0}, {"position": True}, {"chunk_id": "bad-uuid"},
    {"distance": float("nan")}, {"distance": float("inf")}, {"distance": -0.1},
    {"distance": 2.1}, {"distance": True},
])
def test_corrupt_source_or_distance_is_not_returned_as_evidence(changes):
    connection, _ = scripted_connection(rows=[source_row(**changes)])
    with pytest.raises(ValueError):
        find(connection)


@pytest.mark.parametrize("options", [{"top_k": 0}, {"top_k": 21}, {"top_k": True},
                                     {"query_vector": [1.0]}, {"user_id": ""}, {"project_id": " "}])
def test_invalid_search_inputs_fail_before_sql(options):
    connection, _ = scripted_connection()
    with pytest.raises(ValueError):
        find(connection, **options)
    connection.cursor.assert_not_called()


@pytest.mark.parametrize("rows,top_k", [
    ([source_row(), source_row()], 5),
    ([source_row(distance=0.5), source_row(distance=0.1, chunk_id=UUID(int=2))], 5),
    ([source_row(), source_row(chunk_id=UUID(int=2))], 1),
])
def test_duplicate_unordered_or_excess_results_are_rejected(rows, top_k):
    connection, _ = scripted_connection(rows=rows)
    with pytest.raises(ValueError):
        find(connection, top_k=top_k)


def test_storage_failure_does_not_become_an_empty_evidence_result():
    connection, cursor = scripted_connection()
    cursor.fetchall.side_effect = OperationalError("unavailable")
    with pytest.raises(OperationalError):
        find(connection)


@pytest.fixture
def flow(monkeypatch):
    before, before_cursor = scripted_connection()
    after, after_cursor = scripted_connection()
    connector = Mock(side_effect=[before, after])
    monkeypatch.setattr(database, "connect_database", connector)
    client = Mock()
    create = client.with_options.return_value.embeddings.create

    def respond(**kwargs):
        before.__exit__.assert_called_once_with(None, None, None)
        assert connector.call_count == 1
        return SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
                               data=[SimpleNamespace(index=0, embedding=VECTOR)],
                               usage=SimpleNamespace(prompt_tokens=count_tokens(QUESTION)))

    create.side_effect = respond
    return SimpleNamespace(before=before, after=after, before_cursor=before_cursor,
                           after_cursor=after_cursor, connector=connector, client=client, create=create)


def retrieve(flow, **changes):
    return search.retrieve(QUESTION, **{"user_id": "linh", "project_id": "ALPHA",
                                      "client": flow.client, "max_input_tokens": 100, **changes})


def test_question_to_evidence_uses_same_fixed_model_and_checks_access_twice(flow):
    result = retrieve(flow)
    assert result.question == QUESTION and result.project_id == "ALPHA"
    assert result.hits[0].doc_id == "REQ-01"
    assert result.embedding_input_tokens == count_tokens(QUESTION)
    flow.create.assert_called_once_with(model="text-embedding-3-small", input=[QUESTION],
                                        dimensions=1536, encoding_format="float")
    assert flow.before.read_only is True and flow.after.read_only is True
    assert flow.before_cursor.execute.call_count == 1
    assert flow.after_cursor.execute.call_count == 2
    flow.after.__exit__.assert_called_once_with(None, None, None)
    assert json.loads(flow.after_cursor.execute.call_args.args[1][0]) == VECTOR


def test_retrieved_passage_reaches_grounded_prompt_without_source_changes(flow):
    from week4.rag.prompt import build_prompt

    result = retrieve(flow)
    prepared = build_prompt(result)
    payload = json.loads(prepared.user_text)
    assert payload["question"] == result.question
    assert payload["sources"][0]["text"] == result.hits[0].text
    assert prepared.sources[0].hit is result.hits[0]
    assert prepared.sources[0].source_id == "S1"
    assert payload["sources"][0]["doc_id"] == "REQ-01"
    assert len(prepared.to_messages()) == 2


def test_unauthorized_question_never_reaches_provider_or_search_connection(flow):
    flow.before_cursor.fetchone.return_value = {"allowed": False}
    with pytest.raises(PermissionError):
        retrieve(flow)
    flow.create.assert_not_called()
    assert flow.connector.call_count == 1


def test_access_revoked_during_embedding_prevents_passage_read(flow):
    flow.after_cursor.fetchone.return_value = {"allowed": False}
    with pytest.raises(PermissionError):
        retrieve(flow)
    flow.create.assert_called_once()
    flow.after_cursor.fetchall.assert_not_called()
    assert flow.after_cursor.execute.call_count == 1


def test_default_zero_budget_prevents_provider_call(flow):
    with pytest.raises(PermissionError):
        search.retrieve(QUESTION, user_id="linh", project_id="ALPHA", client=flow.client)
    flow.create.assert_not_called()
    assert flow.connector.call_count == 1


def test_provider_failure_does_not_trigger_a_search_or_retry(flow):
    flow.create.side_effect = OpenAIError("fake provider error")
    with pytest.raises(embeddings.EmbeddingRequestError):
        retrieve(flow)
    flow.create.assert_called_once()
    assert flow.connector.call_count == 1


def test_unknown_provider_usage_remains_unknown(flow):
    flow.create.side_effect = None
    flow.create.return_value = SimpleNamespace(model=embeddings.EMBEDDING_MODEL,
                                               data=[SimpleNamespace(index=0, embedding=VECTOR)])
    result = retrieve(flow)
    assert result.embedding_input_tokens is None


def test_authorized_empty_project_returns_no_hits_without_inventing_an_answer(flow):
    flow.after_cursor.fetchall.return_value = []
    result = retrieve(flow)
    assert result.hits == ()
    assert not hasattr(result, "answer")


@pytest.mark.parametrize("question", [None, "", "  ", 123, " word" * 9000])
def test_invalid_question_stops_before_any_connection_or_provider(flow, question):
    with pytest.raises(ValueError):
        search.retrieve(question, user_id="linh", project_id="ALPHA", client=flow.client)
    flow.connector.assert_not_called()
    flow.create.assert_not_called()
