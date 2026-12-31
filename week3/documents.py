"""Read document text with source metadata for each page or text file."""

from pathlib import Path

import tiktoken
from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOKEN_ENCODING = "cl100k_base"


def count_tokens(text: str) -> int:
    encoding = tiktoken.get_encoding(TOKEN_ENCODING)
    token_ids = encoding.encode_ordinary(text)
    return len(token_ids)


def source_record(entry: dict, text: str, page: int | None) -> dict:
    return {
        "doc_id": entry["doc_id"],
        "project_id": entry["project_id"],
        "title": entry["title"],
        "source": entry["path"],
        "page": page,
        "start_char": 0,
        "end_char": len(text),
        "text": text,
    }


def load_document(entry: dict) -> list[dict]:
    path = PROJECT_ROOT / entry["path"]
    suffix = path.suffix.lower()
    if suffix in {".md", ".txt"}:
        text = path.read_text(encoding="utf-8")
        return [source_record(entry, text, None)]

    if suffix == ".pdf":
        reader = PdfReader(path)
        records = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text()
            if not text.strip():
                raise ValueError(f"No text extracted from PDF page {page_number}.")
            records.append(source_record(entry, text, page_number))
        if not records:
            raise ValueError("PDF contains no pages.")
        return records

    raise ValueError("Only Markdown, TXT, and PDF documents are supported.")


def paragraph_ranges(text: str) -> list[tuple[int, int]]:
    ranges = []
    start = 0
    for paragraph in text.split("\n\n"):
        end = min(start + len(paragraph) + 2, len(text))
        if end > start:
            ranges.append((start, end))
        start = end
    return ranges


def split_record(record: dict, max_tokens: int = 500, overlap_tokens: int = 75) -> list[dict]:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive.")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be nonnegative and less than max_tokens.")

    text = record["text"]
    if not text.strip():
        raise ValueError("Source text is empty.")
    ranges = paragraph_ranges(text)
    for start, end in ranges:
        if count_tokens(text[start:end]) > max_tokens:
            raise ValueError("A paragraph exceeds max_tokens; split that paragraph first.")

    chunks = []
    first = 0
    while first < len(ranges):
        last = first
        start = ranges[first][0]
        while last < len(ranges):
            candidate = text[start:ranges[last][1]]
            if count_tokens(candidate) > max_tokens:
                break
            last += 1

        end = ranges[last - 1][1]
        chunk = record.copy()
        chunk["start_char"] = record["start_char"] + start
        chunk["end_char"] = record["start_char"] + end
        chunk["text"] = text[start:end]
        chunk["token_count"] = count_tokens(chunk["text"])
        page_label = record["page"]
        if page_label is None:
            page_label = "text"
        chunk["chunk_id"] = f"{record['doc_id']}:{page_label}:{chunk['start_char']}:{chunk['end_char']}"
        chunks.append(chunk)

        if last == len(ranges):
            break
        next_first = last
        while next_first > first + 1:
            overlap_start = ranges[next_first - 1][0]
            overlap = text[overlap_start:end]
            next_candidate = text[overlap_start:ranges[last][1]]
            if count_tokens(overlap) > overlap_tokens or count_tokens(next_candidate) > max_tokens:
                break
            next_first -= 1
        first = next_first

    return chunks
