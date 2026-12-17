"""Check chunk coverage, overlap, budgets, and source traceability."""

import pytest

from week3.documents import count_tokens, load_document, source_record, split_record


def long_record() -> dict:
    entry = {
        "doc_id": "DEMO-LONG-01",
        "project_id": "ORCHID",
        "title": "Orchid demonstration operations note",
        "path": "week3/demo/orchid_long_note.txt",
    }
    return load_document(entry)[0]


def test_short_record_stays_whole_without_changing_its_input():
    entry = {"doc_id": "EXAMPLE", "project_id": "ORCHID", "title": "Example", "path": "example.txt"}
    record = source_record(entry, "One short paragraph.\n", None)
    chunks = split_record(record)

    assert len(chunks) == 1
    assert chunks[0]["text"] == record["text"]
    assert chunks[0]["page"] is None
    assert chunks[0]["chunk_id"] == "EXAMPLE:text:0:21"
    assert "chunk_id" not in record
    assert split_record(record) == chunks


def test_long_record_is_covered_exactly_and_chunks_preserve_metadata():
    record = long_record()
    text = record["text"]
    chunks = split_record(record)
    assert len(chunks) > 1
    recovered = ""
    cursor = 0
    identifiers = set()
    for chunk in chunks:
        start = chunk["start_char"]
        end = chunk["end_char"]
        assert start <= cursor < end
        assert chunk["text"] == text[start:end]
        assert 0 < chunk["token_count"] <= 500
        assert chunk["token_count"] == count_tokens(chunk["text"])
        for field in ["doc_id", "project_id", "title", "source", "page"]:
            assert chunk[field] == record[field]
        assert chunk["chunk_id"] not in identifiers
        identifiers.add(chunk["chunk_id"])
        recovered += text[cursor:end]
        cursor = end
    assert cursor == len(text)
    assert recovered == text
    assert split_record(record) == chunks


def test_overlap_reuses_whole_paragraphs_within_its_allowance():
    record = long_record()
    text = record["text"]
    chunks = split_record(record)
    overlaps = 0
    for index in range(1, len(chunks)):
        previous = chunks[index - 1]
        current = chunks[index]
        start = current["start_char"]
        assert start > previous["start_char"]
        assert current["end_char"] > previous["end_char"]
        assert text[start - 2:start] == "\n\n"
        overlap = text[start:previous["end_char"]]
        assert count_tokens(overlap) <= 75
        if overlap:
            overlaps += 1
    assert overlaps > 0


def test_zero_overlap_has_adjacent_ranges():
    record = long_record()
    chunks = split_record(record, overlap_tokens=0)
    assert len(chunks) > 1
    assert chunks[0]["start_char"] == 0
    for index in range(1, len(chunks)):
        assert chunks[index]["start_char"] == chunks[index - 1]["end_char"]
    assert chunks[-1]["end_char"] == len(record["text"])


def test_unicode_and_nonzero_source_offsets_are_preserved():
    entry = {"doc_id": "UNICODE", "project_id": "ORCHID", "title": "Unicode", "path": "unicode.pdf"}
    text = "Café.\n\nTea.\n\n雪.\n\nCoffee.\n"
    record = source_record(entry, text, 2)
    record["start_char"] = 100
    record["end_char"] = 100 + len(text)
    chunks = split_record(record, max_tokens=8, overlap_tokens=0)
    assert len(chunks) > 1
    for chunk in chunks:
        start = chunk["start_char"] - 100
        end = chunk["end_char"] - 100
        assert chunk["text"] == text[start:end]
        assert chunk["page"] == 2
        assert chunk["token_count"] <= 8
    assert chunks[0]["start_char"] == 100
    assert chunks[-1]["end_char"] == 100 + len(text)


def test_large_overlap_still_advances_when_only_one_paragraph_fits():
    entry = {"doc_id": "EXAMPLE", "project_id": "ORCHID", "title": "Example", "path": "example.txt"}
    record = source_record(entry, "One.\n\nTwo.\n\nThree.", None)
    chunks = split_record(record, max_tokens=3, overlap_tokens=2)
    assert len(chunks) == 3
    assert chunks[1]["start_char"] == chunks[0]["end_char"]
    assert chunks[2]["end_char"] == len(record["text"])


def test_paragraph_over_budget_is_rejected_instead_of_truncated():
    record = long_record()
    with pytest.raises(ValueError, match="A paragraph exceeds max_tokens"):
        split_record(record, max_tokens=5, overlap_tokens=0)


def test_invalid_settings_are_rejected():
    record = long_record()
    for limit in [0, -1]:
        with pytest.raises(ValueError, match="max_tokens must be positive"):
            split_record(record, max_tokens=limit)
    for overlap in [-1, 500, 501]:
        with pytest.raises(ValueError, match="overlap_tokens must be nonnegative"):
            split_record(record, overlap_tokens=overlap)


def test_empty_source_is_rejected():
    entry = {"doc_id": "EMPTY", "project_id": "ORCHID", "title": "Empty", "path": "empty.txt"}
    record = source_record(entry, " \n\n", None)
    with pytest.raises(ValueError, match="Source text is empty"):
        split_record(record)


def test_pdf_pages_remain_separate():
    entry = {
        "doc_id": "DEMO-PDF-01", "project_id": "ORCHID", "title": "Orchid reference",
        "path": "week3/demo/orchid_reference.pdf",
    }
    records = load_document(entry)
    first = split_record(records[0])
    second = split_record(records[1])
    assert len(first) == len(second) == 1
    assert first[0]["page"] == 1
    assert second[0]["page"] == 2
    assert first[0]["chunk_id"] != second[0]["chunk_id"]
    assert "release coordinator" not in first[0]["text"]
    assert "PostgreSQL" not in second[0]["text"]
