"""Exercise the real search endpoint with stand-in provider/database objects."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import httpx
from fastapi.testclient import TestClient
from openai import APITimeoutError, OpenAIError, RateLimitError
from psycopg import OperationalError

from week3 import api, search
from week3.embeddings import EMBEDDING_MODEL


def example_row():
    text = "Orchid uses PostgreSQL."
    return {
        "chunk_id": f"EXAMPLE:text:0:{len(text)}", "doc_id": "EXAMPLE", "project_id": "ALPHA",
        "title": "Example", "source": "example.txt", "page": None,
        "start_char": 0, "end_char": len(text), "text": text, "token_count": 6,
        "embedding_model": EMBEDDING_MODEL, "distance": 0.2,
    }


def configure_api(monkeypatch, rows=None):
    monkeypatch.setattr(search, "load_dotenv", Mock())
    monkeypatch.setenv("SEARCH_ALLOWED_PROJECT", "ALPHA")
    provider = MagicMock()
    provider.__enter__.return_value = provider
    provider.embeddings.create.return_value = SimpleNamespace(
        model=EMBEDDING_MODEL, data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * 1535)],
    )
    constructor = Mock(return_value=provider)
    monkeypatch.setattr(api, "create_client", constructor)
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [example_row()] if rows is None else rows
    connector = Mock(return_value=connection)
    monkeypatch.setattr(search, "connect_database", connector)
    return TestClient(api.app), provider, constructor, connection, cursor, connector


def test_authorized_search_returns_source_metadata_distance_and_closes_resources(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 200
    assert response.json() == {
        "project_id": "ALPHA", "top_k": 5, "embedding_model": EMBEDDING_MODEL,
        "metric": "cosine_distance", "chunks": [example_row()],
        "max_distance": search.MAX_COSINE_DISTANCE, "status": "context_found", "message": None,
    }
    assert "embedding" not in response.json()["chunks"][0]
    provider.embeddings.create.assert_called_once()
    provider.__exit__.assert_called_once_with(None, None, None)
    connection.__exit__.assert_called_once_with(None, None, None)


def test_cross_project_header_cannot_grant_access_or_trigger_client_setup(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)

    response = client.post(
        "/search", json={"project_id": "BETA", "question": "Which database?"},
        headers={"X-Allowed-Project": "BETA"},
    )

    assert response.status_code == 403
    constructor.assert_not_called()
    connector.assert_not_called()


def test_missing_server_scope_cannot_be_replaced_with_client_header(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    monkeypatch.delenv("SEARCH_ALLOWED_PROJECT")

    response = client.post(
        "/search", json={"project_id": "ALPHA", "question": "Which database?"},
        headers={"X-Allowed-Project": "ALPHA"},
    )

    assert response.status_code == 503
    constructor.assert_not_called()
    connector.assert_not_called()


def test_invalid_bodies_and_caller_controlled_scope_or_top_k_are_rejected(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    bodies = [
        {}, {"project_id": "UNKNOWN", "question": "Which database?"},
        {"project_id": "ALPHA", "question": " \n\t"},
        {"project_id": "ALPHA", "question": 123},
        {"project_id": "ALPHA", "question": "x" * 4001},
        {"project_id": "ALPHA", "question": "hello " * 600},
        {"project_id": "ALPHA", "question": "Which database?", "allowed_project": "ALPHA"},
        {"project_id": "ALPHA", "question": "Which database?", "top_k": 10},
    ]
    for body in bodies:
        assert client.post("/search", json=body).status_code == 422
    constructor.assert_not_called()
    connector.assert_not_called()


def test_empty_project_results_are_a_successful_empty_search(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch, [])

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 200
    assert response.json()["chunks"] == []


def test_api_keeps_five_ranked_chunks_even_when_they_share_a_document(monkeypatch):
    rows = []
    for index in range(5):
        row = example_row()
        row["chunk_id"] = f"EXAMPLE:{index}"
        rows.append(row)
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch, rows)

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 200
    assert response.json()["chunks"] == rows


def test_query_failure_closes_resources_and_returns_no_partial_results(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    cursor.execute.side_effect = OperationalError("Private SQL details")

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 503
    assert "Private SQL details" not in response.text
    assert "chunks" not in response.json()
    provider.embeddings.create.assert_called_once()
    assert connection.__exit__.call_args.args[0] is OperationalError
    assert provider.__exit__.call_args.args[0] is OperationalError


def test_backend_scope_violation_returns_no_passages(monkeypatch):
    row = example_row()
    row["project_id"] = "BETA"
    row["text"] = "Private project passage"
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch, [row])

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 502
    assert "Private project passage" not in response.text
    assert "chunks" not in response.json()
    assert provider.__exit__.call_args.args[0] is search.SearchScopeError


def test_database_failure_is_sanitized_and_does_not_request_embedding(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    connector.side_effect = OperationalError("Private connection details")

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 503
    assert "Private connection details" not in response.text
    provider.embeddings.create.assert_not_called()
    assert provider.__exit__.call_args.args[0] is OperationalError


def test_client_setup_failure_returns_service_unavailable(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    constructor.side_effect = OpenAIError("Private API configuration")

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 503
    assert "Private API configuration" not in response.text
    connector.assert_not_called()


def test_provider_failures_have_explicit_statuses_and_close_resources(monkeypatch):
    request = httpx.Request("POST", "https://example.invalid/embeddings")
    errors = [
        (APITimeoutError(request=request), 504),
        (RateLimitError("Private provider detail", response=httpx.Response(429, request=request), body=None), 503),
        (OpenAIError("Private provider detail"), 502),
    ]
    for error, status in errors:
        client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
        provider.embeddings.create.side_effect = error

        response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

        assert response.status_code == status
        assert "Private provider detail" not in response.text
        cursor.execute.assert_not_called()
        assert provider.__exit__.call_args.args[0] is type(error)
        assert connection.__exit__.call_args.args[0] is type(error)


def test_invalid_embedding_response_never_reaches_retrieval(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)
    provider.embeddings.create.return_value.data[0].embedding = [1.0]

    response = client.post("/search", json={"project_id": "ALPHA", "question": "Which database?"})

    assert response.status_code == 502
    cursor.execute.assert_not_called()


def test_api_has_no_document_mutation_routes(monkeypatch):
    client, provider, constructor, connection, cursor, connector = configure_api(monkeypatch)

    assert client.delete("/search").status_code == 405
    assert client.post("/ingest", json={}).status_code == 404
    constructor.assert_not_called()
    connector.assert_not_called()
