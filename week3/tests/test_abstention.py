"""Check the compact fixture and calibration/held-out separation."""

import json
from collections import Counter
from unittest.mock import Mock

import pytest

from week3 import evaluate
from week3.documents import split_record


def row(action, distance, split="calibration", **extra):
    return {"expected_action": action, "nearest_distance": distance, "split": split,
            "status": "ok", **extra}


def test_compact_fixture_resolves_all_quotes_without_reusing_scenario_sources():
    fixture, entries, records, cases = evaluate.load_abstention_inputs()
    assert len(entries) == len(records) == 12
    assert Counter(case["expected_action"] for case in cases) == {"answer": 30, "abstain": 24, "clarify": 6}
    assert len(cases) == len({case["query_id"] for case in cases}) == 60
    sources_by_split = {split: {s["doc_id"] for c in cases if c["split"] == split
                               for s in c.get("required_evidence", [])} for split in ("calibration", "held_out")}
    assert not sources_by_split["calibration"].intersection(sources_by_split["held_out"])
    chunks = [chunk for record in records for chunk in split_record(record)]
    for case in cases:
        for span in case.get("required_evidence", []):
            assert any(c["doc_id"] == span["doc_id"] and c["start_char"] <= span["start_char"]
                       and c["end_char"] >= span["end_char"] for c in chunks)
    for position in range(1, 11):
        assert len({c["expected_action"] for i, c in enumerate(cases) if i % 10 == position - 1}) > 1


@pytest.mark.parametrize("field,value", [
    ("expected_action", "invalid"), ("project_id", "OTHER"), ("split", "test"),
    ("question", ""),
])
def test_fixture_rejects_invalid_case_fields(tmp_path, field, value):
    fixture = json.loads(evaluate.ABSTENTION_PATH.read_text(encoding="utf-8"))
    fixture["cases"][0][field] = value
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    with pytest.raises(ValueError):
        evaluate.load_abstention_inputs(path)


def test_quote_or_project_drift_is_rejected_before_execution(tmp_path):
    fixture = json.loads(evaluate.ABSTENTION_PATH.read_text(encoding="utf-8"))
    case = next(c for c in fixture["cases"] if c["expected_action"] == "answer")
    case["evidence"][0]["quote"] = "A made-up rule."
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    with pytest.raises(ValueError, match="uniquely match"):
        evaluate.load_abstention_inputs(path)


def test_gate_uses_lower_distance_as_more_similar_and_includes_boundary():
    assert evaluate.passes(row("answer", 0.4), 0.4)
    assert not evaluate.passes(row("answer", 0.4001), 0.4)
    assert not evaluate.passes(row("answer", None), None)


def test_calibration_uses_f1_and_excludes_scope_control():
    rows = [row("answer", 0.2), row("answer", 0.4), row("abstain", 0.8), row("clarify", 0.7),
            row("abstain", 0.1, scope_control=True)]
    result = evaluate.calibrate(rows)
    assert result["threshold"] == 0.4
    assert result["selected_metrics"]["f1"] == 1
    assert result["selected_metrics"]["cases"] == 4
    assert result["selected_metrics"]["fp"] == 0


def test_calibration_rejects_held_out_data_and_operational_failures():
    with pytest.raises(ValueError, match="calibration rows only"):
        evaluate.calibrate([row("answer", 0.2), row("abstain", 0.5, split="held_out")])
    with pytest.raises(ValueError):
        evaluate.calibrate([row("answer", 0.2), row("abstain", 0.5, status="error")])


def test_metrics_report_false_acceptance_and_ambiguity_separately():
    rows = [row("answer", 0.2), row("answer", 0.8), row("abstain", 0.3), row("clarify", 0.4)]
    metrics = evaluate.gate_metrics(rows, 0.5)
    assert (metrics["tp"], metrics["fp"], metrics["fn"], metrics["tn"]) == (1, 2, 1, 0)
    assert metrics["answerable_retention"] == 0.5
    assert metrics["precision"] == 1 / 3
    assert metrics["abstention_false_accept_rate"] == metrics["clarification_pass_rate"] == 1


def test_missing_results_are_errors_not_successful_rejections():
    metrics = evaluate.gate_metrics([row("abstain", None, status="error")], 0.5)
    assert metrics["operational_errors"] == 1
    assert metrics["quality_metrics"] is None
    assert "tn" not in metrics


def test_undefined_precision_is_not_reported_as_perfect():
    metrics = evaluate.gate_metrics([row("answer", 0.5), row("abstain", 0.8)], 0.1)
    assert metrics["precision"] is None
    assert metrics["answerable_retention"] == metrics["f1"] == 0


