"""Pack word-delimited units with LangChain, retaining exact source offsets."""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from week3.chunking.spans import chunks_from_spans, validate_settings
from week3.documents import count_tokens

SEPARATORS = [" ", ""]


def source_spans(text: str, parts: list[str], overlap_tokens: int) -> list[tuple[int, int]]:
    """Keep viable paths through repeated text until the final chunk anchors the end."""
    if not parts or not text.startswith(parts[0]):
        raise ValueError("Library chunk cannot be mapped to a continuous source span.")
    layers = [{0: None}]
    for index, part in enumerate(parts[1:], start=1):
        previous_length = len(parts[index - 1])
        parents = {}
        previous_starts = layers[-1]
        final = index == len(parts) - 1
        start = len(text) - len(part) if final else text.find(part, min(previous_starts) + 1)
        while 0 <= start <= max(previous_starts) + previous_length:
            if text.startswith(part, start):
                for previous in previous_starts:
                    previous_end = previous + previous_length
                    if (previous < start <= previous_end < start + len(part)
                            and count_tokens(text[start:previous_end]) <= overlap_tokens):
                        parents[start] = previous
                        break
            if final:
                break
            start = text.find(part, start + 1)
        if not parents:
            raise ValueError("Library chunk cannot be mapped to a continuous source span.")
        layers.append(parents)
    start = len(text) - len(parts[-1])
    if start not in layers[-1]:
        raise ValueError("Library chunks do not cover the complete source.")
    spans = []
    for index in range(len(parts) - 1, -1, -1):
        spans.append((start, start + len(parts[index])))
        start = layers[index][start]
    return list(reversed(spans))


def split_record(record: dict, max_tokens: int = 500, overlap_tokens: int = 75) -> list[dict]:
    validate_settings(record, max_tokens, overlap_tokens)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_tokens, chunk_overlap=overlap_tokens,
        length_function=count_tokens, separators=SEPARATORS,
        keep_separator="start", strip_whitespace=False,
    )
    text = record["text"]
    spans = source_spans(text, splitter.split_text(text), overlap_tokens)
    return chunks_from_spans(record, spans, max_tokens, overlap_tokens)
