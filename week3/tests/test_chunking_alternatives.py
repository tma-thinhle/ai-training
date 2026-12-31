"""Check alternative chunk boundaries against original source text."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from week3 import documents
from week3.chunking import library as chunking_library, llm as chunking_llm
from week3.chunking.spans import chunks_from_spans


def record(text="Alpha.\n\nBeta.\n\nGamma.\n\nDelta.", page=2, offset=100):
    source = documents.source_record(
        {"doc_id": "DEMO", "project_id": "ORCHID", "title": "Example", "path": "demo.pdf"},
        text, page,
    )
    source.update(start_char=offset, end_char=offset + len(text))
    return source


def client_with_plan(ends):
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(
        status="completed", model=chunking_llm.MODEL,
        output=[], output_text=json.dumps({"chunk_end_paragraphs": ends}),
        usage=SimpleNamespace(input_tokens=250, output_tokens=20),
    )
    return client


def assert_source_coverage(source, chunks, max_tokens, overlap_tokens):
    cursor = source["start_char"]
    previous_start = cursor - 1
    reconstructed = ""
    for chunk in chunks:
        start, end = chunk["start_char"], chunk["end_char"]
        base = source["start_char"]
        assert previous_start < start <= cursor < end
        assert chunk["text"] == source["text"][start - base:end - base]
        assert chunk["token_count"] == documents.count_tokens(chunk["text"]) <= max_tokens
        assert documents.count_tokens(source["text"][start - base:cursor - base]) <= overlap_tokens
        for key in ["doc_id", "project_id", "title", "source", "page"]:
            assert chunk[key] == source[key]
        reconstructed += source["text"][cursor - base:end - base]
        cursor, previous_start = end, start
    assert cursor == source["end_char"]
    assert reconstructed == source["text"]
    assert len({chunk["chunk_id"] for chunk in chunks}) == len(chunks)
    assert "chunk_id" not in source


@pytest.mark.parametrize("text", [
    "  Café.\n\n雪 and tea.\n\nCoffee.\n" * 3,
    "repeat repeat repeat " * 25,
    "No-spaces-雪-Café-" * 30,
    "One.\n\n\n\nTwo.\n\nThree.\n\nFour.\n\nFive.\n\n" * 3,
])
@pytest.mark.parametrize("overlap", [0, 5])
def test_library_preserves_unicode_whitespace_repeated_text_and_offsets(text, overlap):
    source = record(text)
    chunks = chunking_library.split_record(source, max_tokens=15, overlap_tokens=overlap)
    assert len(chunks) > 1
    assert_source_coverage(source, chunks, 15, overlap)
    assert chunks == chunking_library.split_record(source, 15, overlap)


def test_library_splits_an_oversized_paragraph_that_baseline_rejects():
    source = record("This paragraph has many ordinary words. " * 20)
    with pytest.raises(ValueError, match="paragraph exceeds"):
        documents.split_record(source, 30, 5)
    chunks = chunking_library.split_record(source, 30, 5)
    assert len(chunks) > 1
    assert_source_coverage(source, chunks, 30, 5)


@pytest.mark.parametrize("splitter", [chunking_library, chunking_llm])
@pytest.mark.parametrize("settings", [(0, 0), (5, -1), (5, 5)])
def test_alternative_settings_fail_before_chunking(splitter, settings):
    client = client_with_plan([4])
    kwargs = {"client": client} if splitter is chunking_llm else {}
    with pytest.raises(ValueError):
        splitter.split_record(record(), *settings, **kwargs)
    client.responses.create.assert_not_called()


@pytest.mark.parametrize("splitter", [chunking_library, chunking_llm])
def test_alternatives_reject_blank_input(splitter):
    client = client_with_plan([1])
    kwargs = {"client": client} if splitter is chunking_llm else {}
    with pytest.raises(ValueError, match="empty"):
        splitter.split_record(record(" \n\n"), **kwargs)
    client.responses.create.assert_not_called()


def test_llm_chooses_topic_groups_without_rewriting_source():
    source = record()
    client = client_with_plan([2, 4])
    stats = chunking_llm.new_stats()
    chunks = chunking_llm.split_record(source, 20, 3, client=client, stats=stats)
    assert [chunk["text"] for chunk in chunks] == [
        "Alpha.\n\nBeta.\n\n", "Beta.\n\nGamma.\n\nDelta.",
    ]
    assert_source_coverage(source, chunks, 20, 3)
    assert stats == {
        "requests": 1, "input_tokens": 250, "output_tokens": 20,
        "responses_without_usage": 0, "response_models": [chunking_llm.MODEL],
    }
    request = client.responses.create.call_args.kwargs
    assert request["model"] == "gpt-6-luna"
    assert request["text"]["format"]["strict"] is True
    assert request["reasoning"] == {"effort": "low"}
    assert request["store"] is False
    payload = json.loads(request["input"][1]["content"])
    assert "".join(paragraph["text"] for paragraph in payload["paragraphs"]) == source["text"]


@pytest.mark.parametrize("ends", [[], [0, 4], [2, 2, 4], [3, 2, 4], [2], [2, 5, 4], [True, 4], ["2", 4], [2.0, 4]])
def test_llm_rejects_invalid_or_incomplete_boundaries(ends):
    with pytest.raises(ValueError):
        chunking_llm.split_record(record(), client=client_with_plan(ends))


def test_llm_rejects_a_group_over_budget_instead_of_using_baseline():
    with pytest.raises(ValueError, match="group exceeds"):
        chunking_llm.split_record(record(), 5, 0, client=client_with_plan([4]))


def test_llm_overlap_shrinks_to_keep_the_next_group_within_budget():
    source = record()
    chunks = chunking_llm.split_record(source, 4, 3, client=client_with_plan([2, 4]))
    assert_source_coverage(source, chunks, 4, 3)
    assert chunks[1]["start_char"] == chunks[0]["end_char"]


@pytest.mark.parametrize("failure", ["incomplete", "refusal", "invalid_json", "extra_field"])
def test_llm_response_failures_are_rejected(failure):
    client = client_with_plan([4])
    response = client.responses.create.return_value
    if failure == "incomplete":
        response.status = "incomplete"
    elif failure == "refusal":
        response.output = [SimpleNamespace(type="message", content=[SimpleNamespace(type="refusal")])]
    elif failure == "invalid_json":
        response.output_text = "not json"
    else:
        response.output_text = '{"chunk_end_paragraphs": [4], "rewritten_text": "Replacement"}'
    with pytest.raises(ValueError):
        chunking_llm.split_record(record(), client=client)


def test_llm_missing_usage_remains_distinct_from_reported_zero():
    client = client_with_plan([4])
    client.responses.create.return_value.usage = None
    stats = chunking_llm.new_stats()
    chunking_llm.split_record(record(), client=client, stats=stats)
    assert stats["responses_without_usage"] == 1
    assert stats["requests"] == 1


@pytest.mark.parametrize("limit", ["paragraph_size", "paragraph_count", "input_tokens"])
def test_llm_input_limits_reject_before_request(monkeypatch, limit):
    source = record()
    kwargs = {}
    if limit == "paragraph_size":
        kwargs = {"max_tokens": 1, "overlap_tokens": 0}
    elif limit == "paragraph_count":
        monkeypatch.setattr(chunking_llm, "MAX_PARAGRAPHS", 2)
    else:
        monkeypatch.setattr(chunking_llm, "MAX_INPUT_TOKENS", 10)
    client = client_with_plan([4])
    with pytest.raises(ValueError):
        chunking_llm.split_record(source, client=client, **kwargs)
    client.responses.create.assert_not_called()


def test_llm_provider_error_is_not_retried_or_replaced():
    client = client_with_plan([4])
    client.responses.create.side_effect = RuntimeError("provider failed")
    stats = chunking_llm.new_stats()
    with pytest.raises(RuntimeError):
        chunking_llm.split_record(record(), client=client, stats=stats)
    assert client.responses.create.call_count == stats["requests"] == 1


@pytest.mark.parametrize("spans", [[(0, 2), (3, 6)], [(0, 3), (0, 6)], [(0, 3)], []])
def test_source_span_validation_rejects_gaps_duplicates_and_missing_tails(spans):
    with pytest.raises(ValueError):
        chunks_from_spans(record("abcdef"), spans, 10, 2)


def test_library_rejects_unmappable_output(monkeypatch):
    splitter = Mock()
    splitter.split_text.return_value = ["invented text"]
    monkeypatch.setattr(chunking_library, "RecursiveCharacterTextSplitter", Mock(return_value=splitter))
    with pytest.raises(ValueError, match="cannot be mapped"):
        chunking_library.split_record(record())


def test_library_keeps_pdf_pages_separate():
    entry = {"doc_id": "PDF", "project_id": "ORCHID", "title": "PDF", "path": "week3/demo/orchid_reference.pdf"}
    pages = documents.load_document(entry)
    chunks = [chunking_library.split_record(page)[0] for page in pages]
    assert [chunk["page"] for chunk in chunks] == [1, 2]
    assert chunks[0]["chunk_id"] != chunks[1]["chunk_id"]
    assert "release coordinator" not in chunks[0]["text"]
    assert "PostgreSQL" not in chunks[1]["text"]
