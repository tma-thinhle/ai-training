"""Check search scope, input admission and SQL construction with stand-ins."""

from types import SimpleNamespace
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from openai import OpenAIError
from psycopg import OperationalError
from psycopg.rows import dict_row

from week3 import search
from week3.embeddings import EMBEDDING_MODEL, new_embedding_stats


def example_rows():
    rows = []
    for index in range(5):
        rows.append({
            "chunk_id": f"EXAMPLE:text:{index}:{index + 1}", "doc_id": "EXAMPLE",
            "project_id": "ALPHA", "embedding_model": EMBEDDING_MODEL, "distance": index / 10,
        })
    return rows


def stand_in_connection(rows=None):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = example_rows() if rows is None else rows
    return connection, cursor


def stand_in_client():
    client = Mock()
    client.embeddings.create.return_value = SimpleNamespace(
        model=EMBEDDING_MODEL,
        data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * 1535)],
        usage=SimpleNamespace(prompt_tokens=6),
    )
    return client


def test_sql_filters_scope_before_ann_limit_then_orders_ties_without_model_predicate():
    connection, cursor = stand_in_connection()
    vector = [1.0] + [0.0] * 1535

    rows = search.search_chunks(connection, vector, "ALPHA", "ALPHA")

    sql, parameters = cursor.execute.call_args.args
    assert "embedding <=> %s::vector AS distance" in sql
    assert "WHERE project_id = %s" in sql
    assert "AND embedding_model" not in sql
    assert sql.index("WHERE") < sql.index("ORDER BY") < sql.index("LIMIT")
    assert "ORDER BY distance ASC, chunk_id ASC" in sql
    assert "DISTINCT" not in sql
    assert parameters == (vector, "ALPHA", 5)
    assert "ORDER BY distance ASC\nLIMIT" in sql
    assert sql.rindex("ORDER BY") > sql.index("LIMIT")
    assert cursor.execute.call_args_list[0].args == ("SET LOCAL hnsw.iterative_scan = 'strict_order'",)
    connection.cursor.assert_called_once_with(row_factory=dict_row)
    assert rows == example_rows()
    assert len(rows) == 5
    assert all(row["doc_id"] == "EXAMPLE" for row in rows)
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_no_rows_returns_empty_list():
    connection, cursor = stand_in_connection([])

    assert search.search_chunks(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA") == []


def test_cross_project_and_sql_like_project_are_rejected_before_cursor_creation():
    connection, cursor = stand_in_connection()
    for project, error_type in [("BETA", PermissionError), ("ALPHA' OR 1=1 --", ValueError)]:
        with pytest.raises(error_type):
            search.search_chunks(connection, [1.0] + [0.0] * 1535, project, "ALPHA")
    connection.cursor.assert_not_called()


def test_invalid_query_vector_is_rejected_before_cursor_creation():
    connection, cursor = stand_in_connection()
    for vector in [[1.0], [0.0] * 1536, [float("nan")] + [0.0] * 1535]:
        with pytest.raises(ValueError):
            search.search_chunks(connection, vector, "ALPHA", "ALPHA")
    connection.cursor.assert_not_called()


def test_incompatible_or_malformed_backend_rows_are_rejected_as_a_whole():
    invalid_rows = []
    for field, value in [
        ("project_id", "BETA"), ("embedding_model", "other-model"),
        ("distance", None), ("distance", float("nan")), ("distance", True),
    ]:
        row = example_rows()[0]
        row[field] = value
        invalid_rows.append(row)
    for row in invalid_rows:
        connection, cursor = stand_in_connection([example_rows()[0], row])
        with pytest.raises(ValueError):
            search.search_chunks(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA")


def test_backend_cannot_return_more_than_five_chunks():
    connection, cursor = stand_in_connection(example_rows() + example_rows()[:1])
    with pytest.raises(ValueError, match="too many"):
        search.search_chunks(connection, [1.0] + [0.0] * 1535, "ALPHA", "ALPHA")


def test_allowed_scope_is_loaded_from_server_environment(monkeypatch):
    loader = Mock()
    monkeypatch.setattr(search, "load_dotenv", loader)
    monkeypatch.setenv("SEARCH_ALLOWED_PROJECT", " ALPHA ")

    assert search.load_allowed_project() == "ALPHA"

    assert search.CONFIG_PATH == Path(search.__file__).resolve().parents[1] / ".env"
    loader.assert_called_once_with(search.CONFIG_PATH, override=False)


def test_missing_or_invalid_scope_fails_closed(monkeypatch):
    monkeypatch.setattr(search, "load_dotenv", Mock())
    monkeypatch.delenv("SEARCH_ALLOWED_PROJECT", raising=False)
    with pytest.raises(search.SearchConfigurationError):
        search.load_allowed_project()
    for scope in ["", "  ", "UNKNOWN", "ALPHA,BETA"]:
        monkeypatch.setenv("SEARCH_ALLOWED_PROJECT", scope)
        with pytest.raises(search.SearchConfigurationError):
            search.load_allowed_project()


def test_service_authorizes_before_connecting_or_requesting_embedding(monkeypatch):
    connector = Mock()
    monkeypatch.setattr(search, "connect_database", connector)
    client = stand_in_client()

    with pytest.raises(PermissionError):
        search.search_documents(client, "Orchid uses PostgreSQL.", "BETA", "ALPHA")

    connector.assert_not_called()
    client.embeddings.create.assert_not_called()


def test_blank_and_oversized_questions_stop_before_database_or_provider(monkeypatch):
    connector = Mock()
    monkeypatch.setattr(search, "connect_database", connector)
    client = stand_in_client()
    for question in ["", " \n\t", "a" * 4001, "hello " * 600]:
        with pytest.raises(ValueError):
            search.search_documents(client, question, "ALPHA", "ALPHA")
    connector.assert_not_called()
    client.embeddings.create.assert_not_called()


def test_service_preserves_question_and_returns_scoped_rows_with_usage(monkeypatch):
    connection, cursor = stand_in_connection()
    connector = Mock(return_value=connection)
    monkeypatch.setattr(search, "connect_database", connector)
    client = stand_in_client()
    stats = new_embedding_stats()
    question = "  Orchid uses PostgreSQL.\n"

    result = search.search_documents(client, question, "ALPHA", "ALPHA", stats)

    assert result == example_rows()
    client.embeddings.create.assert_called_once_with(
        model=EMBEDDING_MODEL, input=question, dimensions=1536, encoding_format="float",
    )
    assert stats["embedding_requests"] == 1
    assert stats["reported_prompt_tokens"] == 6
    connection.__exit__.assert_called_once_with(None, None, None)


def test_database_connection_failure_stops_before_embedding(monkeypatch):
    connector = Mock(side_effect=OperationalError("Private connection details"))
    monkeypatch.setattr(search, "connect_database", connector)
    client = stand_in_client()

    with pytest.raises(OperationalError):
        search.search_documents(client, "Orchid uses PostgreSQL.", "ALPHA", "ALPHA")

    client.embeddings.create.assert_not_called()


def test_missing_database_configuration_is_identified_before_embedding(monkeypatch):
    monkeypatch.setattr(search, "connect_database", Mock(side_effect=ValueError("DATABASE_URL missing")))
    client = stand_in_client()

    with pytest.raises(search.SearchConfigurationError):
        search.search_documents(client, "Orchid uses PostgreSQL.", "ALPHA", "ALPHA")

    client.embeddings.create.assert_not_called()


def test_provider_failure_exits_database_context_without_executing_search(monkeypatch):
    connection, cursor = stand_in_connection()
    monkeypatch.setattr(search, "connect_database", Mock(return_value=connection))
    client = stand_in_client()
    error = OpenAIError("Simulated provider failure")
    client.embeddings.create.side_effect = error

    with pytest.raises(OpenAIError) as raised:
        search.search_documents(client, "Orchid uses PostgreSQL.", "ALPHA", "ALPHA")

    assert raised.value is error
    cursor.execute.assert_not_called()
    assert connection.__exit__.call_args.args[:2] == (OpenAIError, error)
