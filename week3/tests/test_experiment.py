"""Check evidence scoring, replacement ordering, caches and experiment reports."""

import csv
import json
from contextlib import nullcontext
from unittest.mock import MagicMock, Mock

import pytest

from week3 import evaluate, experiment, ingest
from week3.chunking import compare


def reference():
    return {
        "query_id": "Q", "project_id": "ALPHA", "question": "Which two facts?",
        "relevant_doc_ids": ["A"], "required_evidence": [
            {"doc_id": "A", "source": "a.md", "page": None, "start_char": 10, "end_char": 15, "text": "first"},
            {"doc_id": "A", "source": "a.md", "page": None, "start_char": 30, "end_char": 36, "text": "second"},
        ],
    }


def chunk(text="first", start=10, doc_id="A"):
    return {"chunk_id": f"{doc_id}:{start}", "doc_id": doc_id, "project_id": "ALPHA",
            "source": "a.md", "page": None, "start_char": start,
            "end_char": start + len(text), "text": text}


def test_right_document_without_the_required_passages_is_not_complete_evidence():
    result = evaluate.score_query(reference(), [chunk("elsewhere", 50)])
    assert result["recall_at_5"] == 1
    assert result["evidence_recall_at_5"] == result["all_evidence_at_5"] == 0
    assert result["evidence_completion_rank"] is None


def test_evidence_can_be_completed_across_chunks_without_double_counting():
    result = evaluate.score_query(reference(), [chunk(), chunk(), chunk("second", 30)])
    assert result["evidence_recall_at_5"] == result["all_evidence_at_5"] == 1
    assert result["evidence_completion_rank"] == 3
    assert result["evidence_matches"][0]["chunk_ranks"] == [1, 2]
    partial = evaluate.score_query(reference(), [chunk()])
    assert partial["evidence_recall_at_5"] == 0.5
    assert partial["all_evidence_at_5"] == 0


@pytest.mark.parametrize("changes", [
    {"text": "wrong"}, {"source": "wrong.md"}, {"page": 1}, {"doc_id": "OTHER"},
    {"end_char": 14, "text": "firs"},
])
def test_wrong_identity_content_or_truncated_quote_does_not_count(changes):
    result = evaluate.score_query(reference(), [{**chunk(), **changes}])
    assert result["evidence_recall_at_5"] == 0


def test_library_uses_word_boundaries_and_complete_source_spans():
    entries, records, cases = experiment.load_inputs()
    reports = {name: compare.compare_strategy(records, name) for name in ("paragraph", "library")}
    assert all(report["status"] == "completed" for report in reports.values())
    for left, right in zip(reports["paragraph"]["records"], reports["library"]["records"]):
        assert [(c["start_char"], c["end_char"]) for c in left["chunks"]] != [
            (c["start_char"], c["end_char"]) for c in right["chunks"]]
    assert reports["library"]["settings"]["separators"] == [" ", ""]


def test_embedding_failure_never_starts_database_replacement(tmp_path, monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(ingest, "connect_database", lambda: connection)
    monkeypatch.setattr(ingest, "create_client", lambda: nullcontext(Mock()))
    embed = Mock(side_effect=[[1.0], RuntimeError("private failure")])
    replace = Mock()
    monkeypatch.setattr(ingest, "chunk_vector", embed)
    monkeypatch.setattr(ingest, "replace_active_index", replace)
    report = ingest.ingest_chunks([chunk(), chunk("second", 30)], tmp_path, tmp_path / "cache")
    assert report["status"] == "failed"
    assert report["phase"] == "embeddings"
    assert "private failure" not in (tmp_path / "ingestion.json").read_text()
    replace.assert_not_called()


def test_failed_chunking_does_not_touch_the_index_and_keeps_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "compare_strategy", lambda *args: {
        "status": "failed", "error_type": "ValueError", "records": [],
        "summary": {"strategy": "llm", "status": "failed", "elapsed_seconds": 1},
    })
    ingester = Mock()
    monkeypatch.setattr(ingest, "ingest_chunks", ingester)
    result = experiment.run_strategy([], [], "llm", tmp_path / "llm-chunking", 500, 75, tmp_path, tmp_path)
    assert result["failed_phase"] == "chunking"
    assert (tmp_path / "llm-chunking/chunks.json").exists()
    assert json.loads((tmp_path / "llm-chunking/summary.json").read_text())["status"] == "failed"
    ingester.assert_not_called()


def test_bundle_keeps_readable_strategy_folders_and_never_overwrites_a_run(tmp_path, monkeypatch):
    def strategy(records, cases, name, directory, *args):
        directory.mkdir()
        return {"strategy": name, "status": "completed", "all_evidence_hit_rate_at_5": 0.5}

    monkeypatch.setattr(experiment, "run_strategy", strategy)
    path = tmp_path / "run"
    result = experiment.run_experiment(path, ["paragraph", "library", "llm"])
    assert len(result) == 3
    assert all((path / f"{name}-chunking").is_dir() for name in compare.STRATEGIES)
    with (path / "artifacts/comparison.csv").open(newline="", encoding="utf-8") as stream:
        assert [row["strategy"] for row in csv.DictReader(stream)] == list(compare.STRATEGIES)
    assert len(json.loads((path / "artifacts/questions.json").read_text(encoding="utf-8"))) == 20
    assert {p.name for p in path.iterdir() if p.is_file()} == {"README.md"}
    assert "Đọc file này" in (path / "README.md").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        experiment.run_experiment(path, ["paragraph"])


def test_span_metrics_are_saved_in_csv(tmp_path):
    result = evaluate.score_query(reference(), [chunk()])
    evaluate.write_query_csv(tmp_path / "retrieval.csv", [result])
    with (tmp_path / "retrieval.csv").open(newline="", encoding="utf-8") as stream:
        row = next(csv.DictReader(stream))
    assert row["evidence_recall_at_5"] == "0.5"
    assert row["all_evidence_at_5"] == "0"
    assert json.loads(row["evidence_matches"])[0]["chunk_ranks"] == [1]


def test_main_readme_preserves_failures_and_does_not_call_action_accuracy_answer_correctness(tmp_path):
    (tmp_path / "artifacts").mkdir()
    experiment.write_run_readme(tmp_path, [{
        "strategy": "paragraph", "status": "failed", "answerable_queries": 40,
        "complete_evidence_hit_rate_at_5": 0.825, "failed_or_missing_queries": 1,
        "decision_accuracy": 1.0,
    }], 40)
    text = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "33/40" in text and "1 lỗi xử lý" in text and "Có lỗi" in text
    assert "không phải tỷ lệ câu trả lời LLM đúng" in text
    assert "100%" not in text


def test_benchmark_failure_still_leaves_one_readme_and_nested_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "load_query_vector", lambda *args: None)
    output = tmp_path / "explain"
    report = experiment.benchmark_indexes(output, [], [reference()], "long-documents")
    assert report["status"] == "failed"
    assert {p.name for p in output.iterdir() if p.is_file()} == {"README.md"}
    saved = json.loads((output / "artifacts/benchmark.json").read_text(encoding="utf-8"))
    assert saved["status"] == "failed"
    assert (output / "artifacts/query-after.sql").is_file()
