"""Paragraph-first chunks with exact source ranges and no model/database calls."""

from dataclasses import dataclass
import json
import re

import tiktoken

from week4.ingestion.documents import hash_text

DEFAULT_MAX_TOKENS = 500
TOKEN_ENCODING = "cl100k_base"
PARAGRAPH_BREAK = re.compile(r"\r?\n[ \t]*\r?\n(?:[ \t]*\r?\n)*")
WORDS = re.compile(r"\S+\s*|\s+")


@dataclass(frozen=True)
class Chunk:
    position: int
    start_char: int
    end_char: int
    text: str
    text_hash: str
    token_count: int


def count_tokens(text: str) -> int:
    # Count literal strings such as <|endoftext|> as ordinary document text.
    return len(tiktoken.get_encoding(TOKEN_ENCODING).encode(text, disallowed_special=()))


def _validate_limit(max_tokens: int) -> None:
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens <= 0:
        raise ValueError("Token limit must be a positive integer.")


def chunking_hash(max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
    """Identify the algorithm/settings so changed settings invalidate a skip."""
    _validate_limit(max_tokens)
    settings = {"algorithm": "paragraph-v1", "encoding": TOKEN_ENCODING,
                "max_tokens": max_tokens, "overlap_tokens": 0}
    return hash_text(json.dumps(settings, sort_keys=True, separators=(",", ":")))


def _paragraph_spans(text: str):
    start = 0
    for match in PARAGRAPH_BREAK.finditer(text):
        yield start, match.end()
        start = match.end()
    if start < len(text):
        yield start, len(text)


def _bounded_spans(text: str, start: int, end: int, max_tokens: int):
    """Keep fitting paragraphs whole; split large ones into words, then characters."""
    if count_tokens(text[start:end]) <= max_tokens:
        yield start, end
        return
    for word in WORDS.finditer(text, start, end):
        left, right = word.span()
        if count_tokens(text[left:right]) <= max_tokens:
            yield left, right
            continue
        # Work with Python characters, never decode partial UTF-8 token sequences.
        for stop in range(left + 1, right + 1):
            if count_tokens(text[left:stop]) > max_tokens:
                if stop == left + 1:
                    raise ValueError("Token limit is too small for one character.")
                yield left, stop - 1
                left = stop - 1
                if count_tokens(text[left:stop]) > max_tokens:
                    raise ValueError("Token limit is too small for one character.")
        if left < right:
            yield left, right


def chunk_text(text: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> list[Chunk]:
    """Return ordered source slices; whitespace-only pieces are not indexed.

    Every non-whitespace character is retained once. Gaps can only be whitespace;
    returned text is always exactly text[start_char:end_char]. UUID matching is
    a later step, so repeated equal text still produces separate occurrences.
    """
    _validate_limit(max_tokens)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text must contain non-whitespace characters.")
    chunks = []

    def append_chunk(start: int, end: int) -> None:
        value = text[start:end]
        if value.strip():
            chunks.append(Chunk(len(chunks), start, end, value, hash_text(value), count_tokens(value)))

    pending_start = pending_end = None
    for start, end in _paragraph_spans(text):
        for left, right in _bounded_spans(text, start, end, max_tokens):
            if pending_start is None:
                pending_start, pending_end = left, right
            elif count_tokens(text[pending_start:right]) <= max_tokens:
                pending_end = right
            else:
                append_chunk(pending_start, pending_end)
                pending_start, pending_end = left, right
    if pending_start is not None:
        append_chunk(pending_start, pending_end)
    return chunks
