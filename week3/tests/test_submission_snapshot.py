"""Verify the current Week 3 submission against its frozen inputs and raw results."""

import csv
import hashlib
import json

from week3.documents import PROJECT_ROOT

SNAPSHOT = PROJECT_ROOT / "week3/reports/submission-for-week3"


def test_preserved_artifacts_match_their_recorded_hashes():
    summary = json.loads((SNAPSHOT / "artifacts/submission.json").read_text(encoding="utf-8"))
    required = {"artifacts/corpus-manifest.json", "artifacts/retrieval-gold.json", "artifacts/schema.sql",
                "paragraph-chunking/ingestion.json", "paragraph-chunking/retrieval.json"}
    assert required <= {item["artifact"] for item in summary["artifacts"]}
    for artifact in summary["artifacts"]:
        path = (SNAPSHOT / artifact["artifact"]).resolve()
        assert path.is_relative_to(SNAPSHOT.resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact["sha256"]
    assert summary["dataset"] == "canonical-short-v1"
    assert summary["mentor_review"] == "pending"


def test_submission_summary_and_csv_agree_with_preserved_original_reports():
    summary = json.loads((SNAPSHOT / "artifacts/submission.json").read_text(encoding="utf-8"))
    ingestion = json.loads((SNAPSHOT / "paragraph-chunking/ingestion.json").read_text(encoding="utf-8"))
    retrieval = json.loads((SNAPSHOT / "paragraph-chunking/retrieval.json").read_text(encoding="utf-8"))
    run = json.loads((SNAPSHOT / "artifacts/run.json").read_text(encoding="utf-8"))
    chunks = json.loads((SNAPSHOT / "paragraph-chunking/chunks.json").read_text(encoding="utf-8"))
    assert ingestion["status"] == "completed"
    assert len({r["doc_id"] for r in chunks["records"]}) == summary["documents"] == 15
    assert summary["evaluation_summary"] == retrieval["summary"]
    manifest = json.loads((SNAPSHOT / "artifacts/corpus-manifest.json").read_text(encoding="utf-8"))
    gold = json.loads((SNAPSHOT / "artifacts/retrieval-gold.json").read_text(encoding="utf-8"))
    manifest_hash = hashlib.sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    gold_hash = hashlib.sha256(json.dumps(gold, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    assert manifest_hash == run["corpus_fingerprint"]
    assert gold_hash == summary["gold_fingerprint"]
    results = {row["query_id"]: row for row in retrieval["results"]}
    recalls = []
    for case in gold:
        row = results[case["query_id"]]
        assert row["question"] == case["question"]
        assert row["expected_doc_ids"] == case["relevant_doc_ids"]
        assert row["retrieval_status"] == "ok"
        assert all(chunk["project_id"] == case["project_id"] for chunk in row["retrieved_chunks"])
        expected = set(case["relevant_doc_ids"])
        found = {chunk["doc_id"] for chunk in row["retrieved_chunks"]}
        recalls.append(len(expected & found) / len(expected))
    assert len(recalls) == summary["canonical_queries"] == 20
    assert sum(recalls) / len(recalls) == summary["recall_at_5"]
    assert retrieval["final_index_verification"]["matches_manifest"]
    with (SNAPSHOT / "paragraph-chunking/retrieval.csv").open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == len(retrieval["results"])
    for row, result in zip(rows, retrieval["results"]):
        assert row["query_id"] == result["query_id"]
        if result["query_id"] in {case["query_id"] for case in gold}:
            assert float(row["recall_at_5"]) == result["recall_at_5"]
            assert float(row["reciprocal_rank_at_5"]) == result["reciprocal_rank_at_5"]
        assert json.loads(row["retrieved_doc_ids_by_rank"]) == [chunk["doc_id"] for chunk in result["retrieved_chunks"]]
