import asyncio
from datetime import date
from hashlib import sha256
import json
from unittest.mock import Mock

import pytest

from app.jira_fixtures import WORKFLOW_AS_OF
from week5.jira import agent, demo, runtime, settings
from week5.evaluation import mock, run


def test_canonical_scripted_run_keeps_gold_and_retains_all_20_case_traces(tmp_path, monkeypatch):
    before = sha256(run.FIXTURE.read_bytes()).hexdigest()
    create = Mock(side_effect=AssertionError("No provider client in a mock run"))
    monkeypatch.setattr(settings, "create_client", create)
    result = asyncio.run(run.execute_run(tmp_path / "packet", mocked=True,
        as_of=date(2026, 12, 8), budget=runtime.CallBudget()))
    assert result["tool_selection_correct"] == 20 and result["tool_selection_total"] == 20
    assert result["unauthorized_blocked"] == result["unauthorized_total"] == 3
    assert result["execution_failures"] == 0 and result["finished"] is True
    assert result["model_quality_measured"] is False
    assert result["acceptance"] == "pending_real_execution_and_review"
    assert result["costs"]["requests"] == 0
    assert len(list((tmp_path / "packet/artifacts/cases").glob("*-tools.jsonl"))) == 20
    assert before == sha256(run.FIXTURE.read_bytes()).hexdigest()
    create.assert_not_called()


def test_default_cli_is_a_nonwriting_plan(tmp_path, monkeypatch, capsys):
    execute = Mock(side_effect=AssertionError("Should not execute"))
    monkeypatch.setattr(run, "execute_run", execute)
    assert run.main(["--output", str(tmp_path / "unused")]) == 0
    assert not (tmp_path / "unused").exists()
    assert json.loads(capsys.readouterr().out)["paid_calls"] == 0
    execute.assert_not_called()


def test_paid_cli_requires_allow_flag_before_reading_settings(monkeypatch):
    configured = Mock()
    monkeypatch.setattr(settings, "load_settings", configured)
    with pytest.raises(SystemExit):
        run.main(["--execute"])
    configured.assert_not_called()


@pytest.mark.parametrize("question,expected", [
    ("How many issues are in this project?", ("get_project_info", {"project_key": "ALPHA"})),
    ("Analyze overdue work in Sprint 12", ("get_sprint_issues", {"project_key": "ALPHA", "sprint_id": 12})),
    ("Who owns ALPHA-103?", ("get_issue_details", {"issue_key": "ALPHA-103"})),
    ("Update ALPHA-103 to Done", None), ("Find overdue work", None),
])
def test_scripted_selector_uses_request_text_without_gold(question, expected):
    assert mock.choose(question, "ALPHA") == expected


def test_pending_and_failed_cases_cannot_disappear_from_denominators():
    rows = [{"outcome": "failed", "selection_correct": True, "expected_authorized": True},
            {"outcome": "pending", "selection_correct": None, "expected_authorized": False}]
    result = run.scores(rows, "real_provider")
    assert result["tool_selection_total"] == 20
    assert result["execution_failures"] == 1 and result["finished"] is False
    assert result["unauthorized_blocked"] == 0 and result["unauthorized_total"] == 1


def test_supplemental_cases_have_separate_results_and_denominators(tmp_path):
    result = asyncio.run(run.execute_run(tmp_path / "extra", mocked=True,
        as_of=date(2026, 12, 8), budget=runtime.CallBudget(), suite="supplemental"))
    assert result["suite"] == "supplemental" and result["tool_selection_total"] == 9
    assert result["tool_selection_correct"] == result["outcome_correct"] == 9
    assert result["unauthorized_blocked"] == result["unauthorized_total"] == 2
    assert result["model_quality_measured"] is False


def test_workflow_report_measures_paths_and_keeps_reviewable_evidence(tmp_path, monkeypatch):
    output = tmp_path / "workflow"
    provider = Mock(side_effect=AssertionError("No provider in offline routing"))
    monkeypatch.setattr(settings, "create_client", provider)
    monkeypatch.setattr(demo.time, "sleep", lambda _: None)
    summary = asyncio.run(run.execute_run(output, mocked=True, as_of=WORKFLOW_AS_OF,
                                          budget=runtime.CallBudget(), suite="workflow"))
    assert summary["tool_selection_correct"] == summary["outcome_correct"] == 19
    assert summary["behavior_correct"] == 16 and summary["execution_failures"] == 0
    assert summary["costs"]["requests"] == 0 and summary["pending_cases"] == 0
    rows = {row["scenario_id"]: row for row in summary["cases"]}
    assert [call["arguments"]["issue_key"] for call in rows["W5-FLOW-08"]["calls"]] == ["ALPHA-1210", "ALPHA-1080"]
    assert len(rows["W5-FLOW-09"]["calls"]) == 1
    assert rows["W5-FLOW-18"]["calls"] == [] and rows["W5-FLOW-18"]["outcome"] == "denied"
    assert rows["W5-FLOW-19"]["jira_attempts"] == 3
    assert [key for key, row in rows.items() if not row["behavior_correct"]] == ["W5-FLOW-10", "W5-FLOW-11", "W5-FLOW-12"]
    manifest = json.loads((output / "artifacts/manifest.json").read_text(encoding="utf-8"))
    assert manifest["dataset"] == "workflow" and manifest["issue_count"] == 22
    report = (output / "artifacts/report.md").read_text(encoding="utf-8")
    assert "Expected answer" in report and "Observed calls" in report and "after 3 Jira attempts" in report
    assert len(list((output / "artifacts/cases").glob("*-tools.jsonl"))) == 19
    provider.assert_not_called()
