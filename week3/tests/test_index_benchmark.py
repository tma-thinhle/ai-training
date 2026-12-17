"""Check benchmark input identity and readable measured plans."""

import json
from unittest.mock import Mock

import pytest

from week3 import experiment, run, verify
from week3.documents import load_document, split_record
from week3.ingest import load_manifest


def source_rows():
    record = load_document(load_manifest()[0])[0]
    chunks = split_record(record)
    rows = [{**row, "embedding_dimensions": 1536, "embedding_norm": 1.0}
            for row in verify.expected_rows(chunks).values()]
    return record, rows


def test_active_boundaries_are_reconstructed_from_verified_source_without_models():
    record, rows = source_rows()
    chunks = experiment.active_source_chunks([record], rows)
    assert chunks == split_record(record)


@pytest.mark.parametrize("field,value", [("text", "Changed"), ("embedding_model", "other"),
                                         ("embedding_norm", 0), ("source", "other.md")])
def test_wrong_corpus_or_changed_rows_block_the_benchmark(field, value):
    record, rows = source_rows()
    rows[0][field] = value
    with pytest.raises(ValueError):
        experiment.active_source_chunks([record], rows)


def test_plan_redaction_preserves_operator_measurements_and_index_names():
    plan = {"Plan": {"Node Type": "Index Scan", "Index Name": "idx_chunks_embedding",
                     "Order By": "embedding <=> '[0.1,0.2,0.3]'::vector", "Actual Total Time": 0.12}}
    result = experiment.readable_plan(plan)
    assert "0.1,0.2,0.3" not in json.dumps(result)
    assert result["Plan"]["Index Name"] == "idx_chunks_embedding"
    assert result["Plan"]["Actual Total Time"] == 0.12


def test_plan_walker_includes_nested_access_paths():
    plan = {"Node Type": "Sort", "Plans": [{"Node Type": "Limit", "Plans": [{"Node Type": "Index Scan"}]}]}
    assert [node["Node Type"] for node in experiment.plan_nodes(plan)] == ["Sort", "Limit", "Index Scan"]


def test_cli_explain_uses_selected_data_and_never_enters_rag_pipeline(monkeypatch, tmp_path):
    loader = Mock(return_value=([], ["records"], ["cases"], "time"))
    benchmark = Mock(return_value={"status": "completed"})
    pipeline = Mock()
    monkeypatch.setattr(run, "load_dataset", loader)
    monkeypatch.setattr(experiment, "benchmark_indexes", benchmark)
    monkeypatch.setattr(run, "run_pipeline", pipeline)
    destination = tmp_path / "explain"
    assert run.main(["explain", "--dataset", "long-documents", "--output", str(destination)]) == 0
    benchmark.assert_called_once_with(destination, ["records"], ["cases"], "long-documents")
    pipeline.assert_not_called()
