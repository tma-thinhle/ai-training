"""Use invented vectors and mocked SQL results; no semantic/model-quality claims."""

from dataclasses import replace
from unittest.mock import MagicMock

from psycopg import OperationalError
import pytest

from week4.ingestion.chunking import chunk_text
from week4.ingestion.documents import hash_text
from week4.infra.embeddings import plan_embeddings, validate_vector

VECTOR = [1.0] + [0.0] * 1535


def connection_with_rows(rows):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = rows
    return connection, cursor


def saved(text, vector=None):
    return {"text_hash": hash_text(text), "text": text,
            "embedding": list(VECTOR) if vector is None else vector}


def test_repeated_text_is_requested_once_and_only_uncached_text_is_missing():
    chunks = chunk_text("A\n\nA\n\nB\n\n", max_tokens=2)
    connection, cursor = connection_with_rows([saved("A\n\n")])
    plan = plan_embeddings(connection, chunks)
    assert plan.reused == {hash_text("A\n\n"): VECTOR}
    assert plan.missing == {hash_text("B\n\n"): "B\n\n"}
    sql, parameters = cursor.execute.call_args.args
    assert parameters == ([hash_text("A\n\n"), hash_text("B\n\n")],)
    assert "A\n\n" not in sql
    assert cursor.execute.call_count == 1
    connection.commit.assert_not_called()
    connection.close.assert_not_called()


def test_fully_cached_input_has_nothing_missing_regardless_of_row_order():
    chunks = chunk_text("A\n\nB\n\n", max_tokens=2)
    connection, cursor = connection_with_rows([saved("B\n\n"), saved("A\n\n")])
    plan = plan_embeddings(connection, chunks)
    assert set(plan.reused) == {hash_text("A\n\n"), hash_text("B\n\n")}
    assert plan.missing == {}


def test_empty_cache_reports_each_unique_text_once():
    chunks = chunk_text("A\n\nA\n\nB\n\n", max_tokens=2)
    connection, cursor = connection_with_rows([])
    plan = plan_embeddings(connection, chunks)
    assert plan.reused == {}
    assert list(plan.missing.values()) == ["A\n\n", "B\n\n"]


def test_no_chunks_need_no_cache_query():
    connection, cursor = connection_with_rows([])
    plan = plan_embeddings(connection, [])
    assert plan.reused == plan.missing == {}
    connection.cursor.assert_not_called()


def test_bad_chunk_hash_stops_before_cache_lookup():
    connection, cursor = connection_with_rows([])
    chunk = replace(chunk_text("A")[0], text_hash="wrong")
    with pytest.raises(ValueError, match="hash must match"):
        plan_embeddings(connection, [chunk])
    connection.cursor.assert_not_called()


@pytest.mark.parametrize("kind", ["unrequested", "wrong_text", "duplicate"])
def test_invalid_saved_identity_is_not_silently_treated_as_a_cache_miss(kind):
    row = saved("A\n\n")
    if kind == "unrequested":
        rows = [saved("B\n\n")]
    elif kind == "wrong_text":
        rows = [{**row, "text": "different text"}]
    else:
        rows = [row, row]
    connection, cursor = connection_with_rows(rows)
    with pytest.raises(ValueError, match="identity"):
        plan_embeddings(connection, chunk_text("A\n\n", max_tokens=2))


@pytest.mark.parametrize("bad_vector", [
    [], [1.0], [1.0] * 1537, [0.0] * 1536,
    [float("nan")] + [0.0] * 1535, [float("inf")] + [0.0] * 1535,
    [True] + [0.0] * 1535, ["1"] + [0.0] * 1535,
    [10 ** 400] + [0.0] * 1535,
])
def test_broken_cached_vectors_raise_instead_of_becoming_paid_work(bad_vector):
    connection, cursor = connection_with_rows([saved("A", bad_vector)])
    with pytest.raises(ValueError):
        plan_embeddings(connection, chunk_text("A"))


def test_validation_preserves_values_and_does_not_return_the_original_mutable_list():
    vector = [1.0, -2.0] + [0.0] * 1534
    checked = validate_vector(vector)
    assert checked == vector
    vector[0] = 9.0
    assert checked[0] == 1.0


def test_unavailable_cache_is_not_reported_as_all_embeddings_missing():
    connection, cursor = connection_with_rows([])
    cursor.execute.side_effect = OperationalError("Database unavailable")
    with pytest.raises(OperationalError):
        plan_embeddings(connection, chunk_text("A"))
    cursor.fetchall.assert_not_called()
