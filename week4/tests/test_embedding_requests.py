"""All provider responses are invented; no client or network session is created."""

import traceback
from types import SimpleNamespace
from unittest.mock import Mock

from openai import OpenAIError
import pytest

from week4.infra import embeddings
from week4.ingestion.documents import hash_text

VECTOR_A = [1.0] + [0.0] * 1535
VECTOR_B = [0.0, 1.0] + [0.0] * 1534
MISSING = {hash_text("A"): "A", hash_text("B"): "B"}


def fake_client():
    client = Mock()
    response = SimpleNamespace(
        model=embeddings.EMBEDDING_MODEL,
        data=[SimpleNamespace(index=1, embedding=VECTOR_B),
              SimpleNamespace(index=0, embedding=VECTOR_A)],
        usage=SimpleNamespace(prompt_tokens=2),
    )
    create = client.with_options.return_value.embeddings.create
    create.return_value = response
    return client, create, response


def request(client, missing=None, **limits):
    return embeddings.create_missing_embeddings(
        client, MISSING if missing is None else missing,
        **({"max_texts": 2, "max_input_tokens": 2} | limits),
    )


def test_defaults_block_new_work_before_touching_provider():
    client, create, response = fake_client()
    with pytest.raises(PermissionError):
        embeddings.create_missing_embeddings(client, MISSING)
    client.with_options.assert_not_called()


def test_empty_work_uses_no_client_and_reports_zero_usage():
    batch = embeddings.create_missing_embeddings(None, {})
    assert batch.vectors == {} and batch.input_tokens == 0


def test_one_batch_preserves_inputs_and_maps_shuffled_vectors_by_index():
    client, create, response = fake_client()
    batch = request(client)
    assert batch.vectors == {hash_text("A"): VECTOR_A, hash_text("B"): VECTOR_B}
    assert batch.input_tokens == 2
    client.with_options.assert_called_once_with(max_retries=0, timeout=30.0)
    create.assert_called_once_with(
        model="text-embedding-3-small", input=["A", "B"],
        dimensions=1536, encoding_format="float",
    )


@pytest.mark.parametrize("limits", [{"max_texts": 1}, {"max_input_tokens": 1}])
def test_scope_limits_stop_before_request(limits):
    client, create, response = fake_client()
    with pytest.raises(PermissionError):
        request(client, **limits)
    client.with_options.assert_not_called()


@pytest.mark.parametrize("limits", [{"max_texts": -1}, {"max_texts": True},
                                    {"max_input_tokens": 1.5}])
def test_bad_limits_are_rejected(limits):
    client, create, response = fake_client()
    with pytest.raises(ValueError, match="nonnegative integers"):
        request(client, **limits)
    client.with_options.assert_not_called()


def test_changed_text_cannot_keep_a_stale_hash():
    client, create, response = fake_client()
    with pytest.raises(ValueError, match="hash must match"):
        request(client, {hash_text("A"): "changed"})
    create.assert_not_called()


def test_oversized_text_is_rejected_before_request():
    client, create, response = fake_client()
    text = " a" * 9000
    with pytest.raises(ValueError, match="per-text token"):
        request(client, {hash_text(text): text}, max_input_tokens=10000)
    create.assert_not_called()


def test_too_many_texts_requires_a_smaller_batch():
    client, create, response = fake_client()
    missing = {hash_text(str(i)): str(i) for i in range(2049)}
    with pytest.raises(ValueError, match="2048"):
        request(client, missing, max_texts=2049, max_input_tokens=100000)
    create.assert_not_called()


def test_total_provider_token_limit_is_checked_before_request(monkeypatch):
    client, create, response = fake_client()
    monkeypatch.setattr(embeddings, "MAX_BATCH_TOKENS", 1)
    with pytest.raises(ValueError, match="smaller token batches"):
        request(client)
    create.assert_not_called()


def test_missing_client_does_not_implicitly_create_one():
    with pytest.raises(ValueError, match="client is required"):
        request(None)


@pytest.mark.parametrize("bad_indices", [[0, 0], [-1, 1], [0, 2], [0, True]])
def test_bad_response_indices_are_rejected_after_request(bad_indices):
    client, create, response = fake_client()
    response.data = [SimpleNamespace(index=i, embedding=VECTOR_A) for i in bad_indices]
    with pytest.raises(embeddings.EmbeddingRequestError, match="indices") as caught:
        request(client)
    assert caught.value.input_tokens == 2
    assert create.call_count == 1


@pytest.mark.parametrize("failure", ["model", "count", "vector", "usage"])
def test_invalid_response_is_not_returned_or_retried(failure):
    client, create, response = fake_client()
    if failure == "model":
        response.model = "another-model"
    elif failure == "count":
        response.data.pop()
    elif failure == "vector":
        response.data[0].embedding = [1.0]
    else:
        response.usage.prompt_tokens = -1
    with pytest.raises(embeddings.EmbeddingRequestError):
        request(client)
    assert create.call_count == 1


def test_unknown_usage_remains_unknown_instead_of_zero():
    client, create, response = fake_client()
    response.usage = None
    assert request(client).input_tokens is None


def test_provider_failure_hides_private_details_and_is_not_retried():
    client, create, response = fake_client()
    create.side_effect = OpenAIError("private-test-credential")
    with pytest.raises(embeddings.EmbeddingRequestError) as caught:
        request(client)
    assert caught.value.input_tokens is None
    assert "private-test-credential" not in "".join(traceback.format_exception(caught.value))
    assert create.call_count == 1
