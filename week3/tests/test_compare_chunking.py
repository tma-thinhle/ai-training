"""Check measured chunk preparation used by the main pipeline."""

import json
from contextlib import nullcontext
from unittest.mock import Mock

from week3.chunking import compare
from week3.documents import source_record
from week3.tests.test_chunking_alternatives import client_with_plan


def records():
    return [source_record({"doc_id": "D", "project_id": "ALPHA", "title": "Demo", "path": "demo.txt"},
                          "Alpha.\n\nBeta.\n\nGamma.\n\nDelta.", None)]


def test_local_chunk_preparation_preserves_sources_and_budgets(monkeypatch):
    constructor = Mock(side_effect=AssertionError("Unexpected model setup"))
    monkeypatch.setattr(compare, "create_client", constructor)
    for name in ("paragraph", "library"):
        result = compare.compare_strategy(records(), name, 6, 3)
        assert result["status"] == "completed"
        assert result["summary"]["chunks"] >= 2
        assert result["summary"]["max_chunk_tokens"] <= 6
        assert len(result["records"][0]["source_sha256"]) == 64
    constructor.assert_not_called()


def test_llm_preparation_records_usage_and_overlap(monkeypatch):
    monkeypatch.setattr(compare, "create_client", lambda: nullcontext(client_with_plan([2, 4])))
    result = compare.compare_strategy(records(), "llm", 20, 3)
    assert result["status"] == "completed"
    assert result["summary"]["model_requests"] == 1
    assert result["summary"]["input_tokens"] == 250
    assert result["summary"]["overlap_tokens"] == 2
    assert len(result["settings"]["prompt_sha256"]) == 64


def test_failed_preparation_retains_completed_sources_and_sanitizes_error(monkeypatch):
    client = client_with_plan([4])
    client.responses.create.side_effect = [client.responses.create.return_value, RuntimeError("private detail")]
    monkeypatch.setattr(compare, "create_client", lambda: nullcontext(client))
    inputs = records() + [{**records()[0], "doc_id": "SECOND"}]
    result = compare.compare_strategy(inputs, "llm")
    assert result["status"] == "failed"
    assert result["summary"]["completed_records"] == 1
    assert result["active_record"]["doc_id"] == "SECOND"
    assert "private detail" not in json.dumps(result)


def test_interrupted_preparation_remains_distinct_from_success(monkeypatch):
    client = client_with_plan([4])
    client.responses.create.side_effect = KeyboardInterrupt()
    monkeypatch.setattr(compare, "create_client", lambda: nullcontext(client))
    result = compare.compare_strategy(records(), "llm")
    assert result["status"] == "interrupted"
    assert result["summary"]["completed_records"] == 0
