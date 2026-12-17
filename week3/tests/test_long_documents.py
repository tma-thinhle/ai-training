"""Validate the separate long corpus and stable source-passage references."""

import hashlib
import json
from collections import Counter

from week3.chunking import library
from week3.chunking.spans import chunks_from_spans
from week3.documents import PROJECT_ROOT, count_tokens, load_document, split_record
from week3.ingest import load_manifest

MANIFEST = PROJECT_ROOT / "data/long-documents/manifest.json"
QUESTIONS = PROJECT_ROOT / "data/evaluation/long_questions.json"


def test_long_corpus_has_ten_distinct_substantial_documents_without_replacing_short_ids():
    entries = load_manifest(MANIFEST)
    short_ids = {entry["doc_id"] for entry in load_manifest()}
    assert len(entries) == 10
    assert len(list(MANIFEST.parent.glob("*.md"))) == 10
    assert not short_ids.intersection(entry["doc_id"] for entry in entries)
    assert Counter(entry["project_id"] for entry in entries) == {"ALPHA": 4, "BETA": 3, "GAMMA": 3}
    for entry in entries:
        record = load_document(entry)[0]
        assert 2000 <= count_tokens(record["text"]) <= 4000
        assert entry["token_count"] == count_tokens(record["text"])
        assert hashlib.sha256(record["text"].encode("utf-8")).hexdigest() == entry["text_sha256"]


def test_twenty_questions_reference_exact_same_project_source_passages():
    entries = {entry["doc_id"]: entry for entry in load_manifest(MANIFEST)}
    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    assert len(cases) == len({case["query_id"] for case in cases}) == 20
    assert Counter(case["relevant_doc_ids"][0] for case in cases) == {doc_id: 2 for doc_id in entries}
    assert sum(len(case["required_evidence"]) > 1 for case in cases) == 9
    for case in cases:
        assert case["question"].strip() and case["expected_answer"].strip()
        assert case["dataset_id"] == "long-documents-v1"
        assert case["evidence_match"] == "all_spans_fully_contained_in_returned_source_chunks"
        for span in case["required_evidence"]:
            entry = entries[span["doc_id"]]
            text = load_document(entry)[0]["text"]
            assert span["doc_id"] in case["relevant_doc_ids"]
            assert entry["project_id"] == case["project_id"]
            assert span["source"] == entry["path"]
            assert span["page"] is None
            assert 0 <= span["start_char"] < span["end_char"] <= len(text)
            assert text[span["start_char"]:span["end_char"]] == span["text"]
            assert text.count(span["text"]) == 1
            assert span["source_text_sha256"] == entry["text_sha256"]


def test_both_local_splitters_cover_long_sources_with_multiple_valid_chunks():
    for entry in load_manifest(MANIFEST):
        record = load_document(entry)[0]
        for splitter in [split_record, library.split_record]:
            chunks = splitter(record)
            assert len(chunks) >= 4
            spans = [(chunk["start_char"], chunk["end_char"]) for chunk in chunks]
            assert chunks_from_spans(record, spans, 500, 75) == chunks
            assert all(chunk["project_id"] == entry["project_id"] for chunk in chunks)


def test_reference_passages_can_be_retained_in_valid_baseline_chunks():
    chunks_by_doc = {}
    for entry in load_manifest(MANIFEST):
        chunks_by_doc[entry["doc_id"]] = split_record(load_document(entry)[0])
    for case in json.loads(QUESTIONS.read_text(encoding="utf-8")):
        for span in case["required_evidence"]:
            assert any(
                chunk["start_char"] <= span["start_char"] and chunk["end_char"] >= span["end_char"]
                for chunk in chunks_by_doc[span["doc_id"]]
            )
