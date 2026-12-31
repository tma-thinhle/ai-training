"""Prepare measured, source-traceable chunks for the main flow."""

import hashlib
from contextlib import nullcontext
from datetime import datetime, timezone
from importlib.metadata import version
from time import perf_counter

from week3 import documents
from week3.chunking import library as chunking_library, llm as chunking_llm
from week3.chunking.spans import chunks_from_spans
from week3.embeddings import create_client

STRATEGIES = ("paragraph", "library", "llm")


def compare_strategy(
    records: list[dict], strategy: str, max_tokens: int = 500, overlap_tokens: int = 75,
) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError("Unknown chunking strategy.")
    stats = chunking_llm.new_stats()
    report = {
        "strategy": strategy, "status": "running", "records": [], "activity": stats,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "max_tokens": max_tokens, "overlap_tokens": overlap_tokens,
            "token_encoding": documents.TOKEN_ENCODING,
            "tiktoken_version": version("tiktoken"),
        },
        "limitations": [
            "Chunk statistics do not measure semantic or retrieval quality.",
            "Runtime is one sequential observation, not a repeated benchmark.",
            "Timing excludes extraction/imports/tokenizer warmup; includes client setup, splitting and validation.",
            "Overlap is an upper bound; boundaries can produce less overlap.",
        ],
    }
    if strategy == "library":
        report["settings"].update(
            library="langchain-text-splitters", library_version=version("langchain-text-splitters"),
            separators=chunking_library.SEPARATORS, keep_separator="start", strip_whitespace=False,
        )
    if strategy == "llm":
        report["settings"].update(
            model=chunking_llm.MODEL, reasoning_effort="low",
            max_input_tokens=chunking_llm.MAX_INPUT_TOKENS,
            max_paragraphs=chunking_llm.MAX_PARAGRAPHS,
            max_output_tokens=chunking_llm.MAX_OUTPUT_TOKENS,
            prompt_sha256=hashlib.sha256(chunking_llm.PROMPT.encode("utf-8")).hexdigest(),
            openai_version=version("openai"),
        )
        report["limitations"].append(
            "Boundary generation can vary between runs. Returned usage excludes unknown failed-request usage."
        )
    started = perf_counter()
    try:
        with create_client() if strategy == "llm" else nullcontext(None) as client:
            for record in records:
                report["active_record"] = {"doc_id": record["doc_id"], "page": record["page"]}
                record_started = perf_counter()
                if strategy == "llm":
                    chunks = chunking_llm.split_record(
                        record, max_tokens, overlap_tokens, client=client, stats=stats,
                    )
                else:
                    splitter = documents if strategy == "paragraph" else chunking_library
                    chunks = splitter.split_record(record, max_tokens, overlap_tokens)
                spans = [
                    (chunk["start_char"] - record["start_char"],
                     chunk["end_char"] - record["start_char"])
                    for chunk in chunks
                ]
                if chunks_from_spans(record, spans, max_tokens, overlap_tokens) != chunks:
                    raise ValueError("Chunk metadata does not match the source spans.")
                details = []
                previous_end = record["start_char"]
                for chunk in chunks:
                    start = chunk["start_char"] - record["start_char"]
                    overlap_end = previous_end - record["start_char"]
                    details.append({
                        **chunk,
                        "overlap_chars": max(0, previous_end - chunk["start_char"]),
                        "overlap_tokens": documents.count_tokens(record["text"][start:overlap_end]),
                    })
                    previous_end = chunk["end_char"]
                report["records"].append({
                    "doc_id": record["doc_id"], "project_id": record["project_id"],
                    "source": record["source"], "page": record["page"],
                    "start_char": record["start_char"], "end_char": record["end_char"],
                    "source_sha256": hashlib.sha256(record["text"].encode("utf-8")).hexdigest(),
                    "source_tokens": documents.count_tokens(record["text"]),
                    "elapsed_seconds": perf_counter() - record_started,
                    "chunks": details,
                })
        report.pop("active_record", None)
        report["status"] = "completed"
    except KeyboardInterrupt:
        report["status"] = "interrupted"
    except Exception as error:
        report["status"] = "failed"
        report["error_type"] = type(error).__name__
    report["elapsed_seconds"] = perf_counter() - started
    chunks = [chunk for record in report["records"] for chunk in record["chunks"]]
    counts = [chunk["token_count"] for chunk in chunks]
    report["summary"] = {
        "strategy": strategy, "status": report["status"],
        "source_records": len(records), "completed_records": len(report["records"]),
        "chunks": len(chunks), "chunk_tokens": sum(counts),
        "min_chunk_tokens": min(counts, default=0), "max_chunk_tokens": max(counts, default=0),
        "mean_chunk_tokens": sum(counts) / len(counts) if counts else 0,
        "overlap_chars": sum(chunk["overlap_chars"] for chunk in chunks),
        "overlap_tokens": sum(chunk["overlap_tokens"] for chunk in chunks),
        "elapsed_seconds": report["elapsed_seconds"],
        "model_requests": stats["requests"], "input_tokens": stats["input_tokens"],
        "output_tokens": stats["output_tokens"],
    }
    return report


