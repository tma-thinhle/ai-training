import asyncio
from datetime import date
from hashlib import sha256
import json
from unittest.mock import Mock

import pytest

from week5.jira import agent, runtime, settings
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
