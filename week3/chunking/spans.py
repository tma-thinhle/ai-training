"""Validate exact source spans shared by the comparison chunkers."""

from week3.documents import count_tokens


def validate_settings(record: dict, max_tokens: int, overlap_tokens: int) -> None:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive.")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be nonnegative and less than max_tokens.")
    if not record["text"].strip():
        raise ValueError("Source text is empty.")


def chunks_from_spans(
    record: dict, spans: list[tuple[int, int]], max_tokens: int, overlap_tokens: int,
) -> list[dict]:
    validate_settings(record, max_tokens, overlap_tokens)
    text = record["text"]
    previous_start, previous_end = -1, 0
    chunks = []
    for start, end in spans:
        if not (previous_start < start <= previous_end < end <= len(text)):
            raise ValueError("Chunk spans must cover the source in order without gaps.")
        chunk_text = text[start:end]
        tokens = count_tokens(chunk_text)
        if tokens > max_tokens:
            raise ValueError("A chunk exceeds max_tokens.")
        if count_tokens(text[start:previous_end]) > overlap_tokens:
            raise ValueError("Chunk overlap exceeds overlap_tokens.")
        chunk = record.copy()
        chunk.update(
            start_char=record["start_char"] + start,
            end_char=record["start_char"] + end,
            text=chunk_text, token_count=tokens,
        )
        page = record["page"] if record["page"] is not None else "text"
        chunk["chunk_id"] = f"{record['doc_id']}:{page}:{chunk['start_char']}:{chunk['end_char']}"
        chunks.append(chunk)
        previous_start, previous_end = start, end
    if previous_end != len(text):
        raise ValueError("Chunk spans do not cover the complete source.")
    return chunks
