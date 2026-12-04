"""Check embedding requests and reject invalid numerical responses."""

from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock

import pytest
from openai import OpenAIError

from week3 import embeddings
from week3.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embed_text, new_embedding_stats


def example_client(vector=None):
    if vector is None:
        vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    item = SimpleNamespace(index=0, embedding=vector)
    response = SimpleNamespace(model=EMBEDDING_MODEL, data=[item])
    client = Mock()
    client.embeddings.create.return_value = response
    return client


def test_request_preserves_text_and_returns_the_vector():
    client = example_client()
    text = "  Orchid uses PostgreSQL.\n"

    vector = embed_text(client, text)

    client.embeddings.create.assert_called_once_with(
        model=EMBEDDING_MODEL, input=text,
        dimensions=EMBEDDING_DIMENSIONS, encoding_format="float",
    )
    assert vector == [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


def test_blank_text_is_rejected_before_requesting_an_embedding():
    client = example_client()
    for text in ["", "  ", "\n\t"]:
        with pytest.raises(ValueError, match="input must contain text"):
            embed_text(client, text)
    client.embeddings.create.assert_not_called()


def test_unexpected_response_model_is_rejected():
    client = example_client()
    client.embeddings.create.return_value.model = "different-model"
    with pytest.raises(ValueError, match="unexpected model"):
        embed_text(client, "Orchid uses PostgreSQL.")


def test_missing_or_multiple_results_are_rejected():
    client = example_client()
    response = client.embeddings.create.return_value
    item = response.data[0]
    for items in [[], [item, item]]:
        response.data = items
        with pytest.raises(ValueError, match="Expected one embedding result"):
            embed_text(client, "Orchid uses PostgreSQL.")


def test_unexpected_result_index_is_rejected():
    client = example_client()
    client.embeddings.create.return_value.data[0].index = 1
    with pytest.raises(ValueError, match="unexpected index"):
        embed_text(client, "Orchid uses PostgreSQL.")


def test_wrong_dimensions_are_rejected():
    for length in [0, EMBEDDING_DIMENSIONS - 1, EMBEDDING_DIMENSIONS + 1]:
        client = example_client([1.0] * length)
        with pytest.raises(ValueError, match="unexpected number of dimensions"):
            embed_text(client, "Orchid uses PostgreSQL.")


def test_non_finite_values_are_rejected():
    for invalid in [float("nan"), float("inf"), float("-inf")]:
        client = example_client()
        client.embeddings.create.return_value.data[0].embedding[7] = invalid
        with pytest.raises(ValueError, match="finite numbers"):
            embed_text(client, "Orchid uses PostgreSQL.")


def test_non_numeric_values_are_rejected():
    for invalid in ["0.1", True, None]:
        client = example_client()
        client.embeddings.create.return_value.data[0].embedding[7] = invalid
        with pytest.raises(ValueError, match="finite numbers"):
            embed_text(client, "Orchid uses PostgreSQL.")


def test_zero_vector_is_rejected():
    client = example_client([0.0] * EMBEDDING_DIMENSIONS)
    with pytest.raises(ValueError, match="must not be zero"):
        embed_text(client, "Orchid uses PostgreSQL.")


def test_integer_values_are_returned_as_floats():
    client = example_client([1] + [0] * (EMBEDDING_DIMENSIONS - 1))
    vector = embed_text(client, "Orchid uses PostgreSQL.")
    assert type(vector[0]) is float
    assert type(vector[-1]) is float


def test_provider_error_propagates_to_the_caller():
    client = example_client()
    error = OpenAIError("Simulated provider error")
    client.embeddings.create.side_effect = error
    with pytest.raises(OpenAIError) as raised:
        embed_text(client, "Orchid uses PostgreSQL.")
    assert raised.value is error


def test_client_configuration_preserves_environment_and_disables_retries(monkeypatch):
    loader = Mock()
    constructor = Mock()
    monkeypatch.setattr(embeddings, "load_dotenv", loader)
    monkeypatch.setattr(embeddings, "OpenAI", constructor)

    assert embeddings.create_client() is constructor.return_value

    assert embeddings.CONFIG_PATH == Path(embeddings.__file__).resolve().parents[1] / ".env"
    loader.assert_called_once_with(embeddings.CONFIG_PATH, override=False)
    constructor.assert_called_once_with(timeout=30, max_retries=0)


def test_usage_counts_provider_tokens_even_if_vector_validation_fails():
    client = example_client([1.0])
    client.embeddings.create.return_value.usage = SimpleNamespace(prompt_tokens=7)
    stats = new_embedding_stats()

    with pytest.raises(ValueError, match="dimensions"):
        embed_text(client, "Orchid uses PostgreSQL.", stats)

    assert stats == {
        "embedding_requests": 1, "reused_chunks": 0,
        "reported_prompt_tokens": 7, "responses_without_usage": 0,
    }


def test_failed_request_is_counted_without_inventing_token_usage():
    client = example_client()
    client.embeddings.create.side_effect = OpenAIError("Simulated failure")
    stats = new_embedding_stats()

    with pytest.raises(OpenAIError):
        embed_text(client, "Orchid uses PostgreSQL.", stats)

    assert stats["embedding_requests"] == 1
    assert stats["reported_prompt_tokens"] == 0


def test_missing_usage_is_distinguished_from_reported_zero_tokens():
    client = example_client()
    stats = new_embedding_stats()

    embed_text(client, "Orchid uses PostgreSQL.", stats)

    assert stats["responses_without_usage"] == 1
    assert stats["reported_prompt_tokens"] == 0
