"""Check the single CLI, offline plans and shared-pipeline failure reporting."""

import json
from unittest.mock import Mock

import pytest

from week3 import run, ingest
from week3.storage import DatabaseConfigurationError


@pytest.mark.parametrize("dataset,count", [("short-documents", 15), ("long-documents", 10), ("retrieval-abstention", 12)])
def test_plan_uses_selected_dataset_without_database_or_model(dataset, count, monkeypatch, capsys):
    client = Mock(side_effect=AssertionError("Unexpected model setup"))
    database = Mock(side_effect=AssertionError("Unexpected DB connection"))
    monkeypatch.setattr(run, "create_client", client)
    monkeypatch.setattr(ingest, "connect_database", database)
    assert run.main(["plan", "--dataset", dataset]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["dataset"] == dataset and result["documents"] == count
    assert result["chunk_count"] > 0
    client.assert_not_called()
    database.assert_not_called()


def test_llm_plan_reports_unknown_chunks_without_boundary_calls(monkeypatch, capsys):
    client = Mock(side_effect=AssertionError("Unexpected model setup"))
    monkeypatch.setattr(run, "create_client", client)
    assert run.main(["plan", "--chunker", "llm"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["chunk_count"] is None and result["boundary_requests"] == 10
    client.assert_not_called()


def test_schema_command_does_not_load_a_dataset(monkeypatch):
    initializer = Mock()
    loader = Mock()
    monkeypatch.setattr(run, "initialize_database", initializer)
    monkeypatch.setattr(run, "load_dataset", loader)
    assert run.main(["init-db"]) == 0
    initializer.assert_called_once_with()
    loader.assert_not_called()


def test_missing_database_configuration_has_safe_hint(monkeypatch, capsys):
    monkeypatch.setattr(run, "initialize_database", Mock(side_effect=DatabaseConfigurationError("private detail")))
    assert run.main(["init-db"]) == 1
    message = capsys.readouterr().err
    assert "DATABASE_URL" in message and "repository-root .env" in message
    assert "private detail" not in message


def test_preflight_failure_stops_before_client_setup(monkeypatch, capsys):
    monkeypatch.setattr(run, "load_dataset", Mock(side_effect=ValueError("private detail")))
    client = Mock()
    monkeypatch.setattr(run, "create_client", client)
    assert run.main(["test"]) == 1
    client.assert_not_called()
    assert "private detail" not in capsys.readouterr().err


@pytest.mark.parametrize("command", ["ingest", "evaluate", "evaluate-cached", "evaluate-plan", "verify-index"])
def test_obsolete_execution_commands_are_rejected(command):
    with pytest.raises(SystemExit):
        run.main([command])
