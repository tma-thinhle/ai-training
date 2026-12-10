"""Verify exact evidence ranges, size limits and fallback on substantial plain text."""

from pathlib import Path

import pytest

from week4.ingestion.chunking import chunk_text, chunking_hash, count_tokens
from week4.ingestion.documents import hash_text, load_documents


def check_source_coverage(text, chunks, limit):
    assert chunks
    previous_end = 0
    for position, chunk in enumerate(chunks):
        assert chunk.position == position
        assert previous_end <= chunk.start_char < chunk.end_char <= len(text)
        assert not text[previous_end:chunk.start_char].strip()
        assert chunk.text == text[chunk.start_char:chunk.end_char]
        assert chunk.text.strip()
        assert chunk.text_hash == hash_text(chunk.text)
        assert chunk.token_count == count_tokens(chunk.text) <= limit
        previous_end = chunk.end_char
    assert not text[previous_end:].strip()


def test_demo_body_stays_one_exact_chunk_at_the_default_limit():
    path = Path(__file__).resolve().parents[2] / "data/week4/documents.json"
    document = load_documents(path)[0]
    chunks = chunk_text(document.body)
    assert len(chunks) == 1
    assert chunks[0].text == document.body
    check_source_coverage(document.body, chunks, 500)


def test_fitting_paragraphs_are_grouped_without_changing_separators():
    text = "First paragraph.\n\nSecond paragraph."
    assert chunk_text(text, max_tokens=count_tokens(text))[0].text == text
    assert len(chunk_text(text, max_tokens=count_tokens(text))) == 1


@pytest.mark.parametrize("separator", ["\n\n", "\r\n\r\n", "\n \n", "\r\n\t\r\n"])
def test_paragraph_boundary_is_kept_when_the_combination_is_too_large(separator):
    first, second = "First paragraph.", "Second paragraph."
    text = first + separator + second
    limit = max(count_tokens(first + separator), count_tokens(second))
    assert count_tokens(text) > limit
    chunks = chunk_text(text, max_tokens=limit)
    assert [c.text for c in chunks] == [first + separator, second]
    check_source_coverage(text, chunks, limit)


def test_large_paragraph_splits_at_word_boundaries():
    text = "alpha beta gamma delta " * 1500
    chunks = chunk_text(text, max_tokens=40)
    assert len(chunks) > 10
    check_source_coverage(text, chunks, 40)
    for chunk in chunks[:-1]:
        assert chunk.text[-1].isspace()


def test_large_unbroken_text_also_fits_without_discarding_characters():
    text = "abcdefghijklmnopqrstuvwxyz0123456789" * 100
    chunks = chunk_text(text, max_tokens=30)
    assert len(chunks) > 1
    check_source_coverage(text, chunks, 30)
    assert "".join(c.text for c in chunks) == text


def test_repeated_equal_text_has_separate_ranges_and_the_same_hash():
    paragraph = "Repeated paragraph.\n\n"
    text = paragraph * 3
    chunks = chunk_text(text, max_tokens=count_tokens(paragraph))
    assert len(chunks) == 3
    assert len({c.text_hash for c in chunks}) == 1
    assert len({(c.start_char, c.end_char) for c in chunks}) == 3
    check_source_coverage(text, chunks, count_tokens(paragraph))


@pytest.mark.parametrize("text", [
    "Lịch phát hành.\n\nNgày 3 tháng 12. " * 20,
    "😀🧠🚀" * 100,
    "  Intro.\n\n" + " \t\n" * 200 + "Tail.  ",
    "The literal string <|endoftext|> is document data. " * 30,
])
def test_unicode_whitespace_and_special_looking_text_preserve_evidence(text):
    chunks = chunk_text(text, max_tokens=24)
    check_source_coverage(text, chunks, 24)


def test_impossibly_small_unicode_budget_fails_without_broken_text():
    assert count_tokens("😀") > 1
    with pytest.raises(ValueError, match="one character"):
        chunk_text("😀", max_tokens=1)


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, None])
def test_invalid_limit_is_rejected(limit):
    with pytest.raises(ValueError, match="positive integer"):
        chunk_text("A paragraph.", max_tokens=limit)
    with pytest.raises(ValueError, match="positive integer"):
        chunking_hash(limit)


@pytest.mark.parametrize("text", [None, "", " \n\t"])
def test_blank_or_nontext_body_is_rejected(text):
    with pytest.raises(ValueError, match="non-whitespace"):
        chunk_text(text)


def test_same_settings_are_repeatable_and_a_limit_change_invalidates_the_skip():
    text = "Some unchanged body.\n\nMore evidence."
    assert chunk_text(text, 10) == chunk_text(text, 10)
    assert chunking_hash(10) == chunking_hash(10)
    assert chunking_hash(10) != chunking_hash(11)
