"""Check settings and sanitized failures with dummy URLs and no network calls."""

import os
import traceback
from unittest.mock import Mock, sentinel

import psycopg
import pytest

from week4.infra import database
from week4.ingestion.documents import PROJECT_ROOT

# Public, fake credentials for isolated tests only.
DUMMY_URL = "postgresql://demo:dummy-password@127.0.0.1:15432/training"
PROCESS_URL = "postgresql://demo:other-dummy@127.0.0.1:15432/other_training"


@pytest.fixture
def setup_database(monkeypatch, tmp_path):
    settings_file = tmp_path / ".env"
    monkeypatch.setattr(database, "CONFIG_PATH", settings_file)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    connector = Mock(return_value=sentinel.connection)
    monkeypatch.setattr(database.psycopg, "connect", connector)
    return settings_file, connector


def test_default_database_settings_path_is_at_repository_root():
    assert database.CONFIG_PATH == PROJECT_ROOT / ".env"


def test_process_setting_wins_without_reading_file(setup_database, monkeypatch):
    settings_file, connector = setup_database
    monkeypatch.setenv("DATABASE_URL", PROCESS_URL)
    reader = Mock(side_effect=AssertionError("File must not be read"))
    monkeypatch.setattr(database, "dotenv_values", reader)
    assert database.connect_database() is sentinel.connection
    assert connector.call_args.args == (PROCESS_URL,)
    reader.assert_not_called()


def test_root_file_fallback_does_not_modify_process_settings(setup_database):
    settings_file, connector = setup_database
    settings_file.write_text(f'DATABASE_URL="{DUMMY_URL}"\n', encoding="utf-8")
    assert database.connect_database() is sentinel.connection
    assert connector.call_args.args == (DUMMY_URL,)
    assert connector.call_args.kwargs == {"connect_timeout": 10, "application_name": "week4"}
    assert "DATABASE_URL" not in os.environ


def test_file_url_keeps_dollar_expressions_literal(setup_database):
    settings_file, connector = setup_database
    literal_url = "postgresql://demo:${NOT_A_VARIABLE}@127.0.0.1:15432/training"
    settings_file.write_text(f"DATABASE_URL={literal_url}\n", encoding="utf-8")
    database.connect_database()
    assert connector.call_args.args == (literal_url,)


@pytest.mark.parametrize("value", ["", "  "])
def test_explicit_empty_process_setting_cannot_fall_back_to_another_database(
        setup_database, monkeypatch, value):
    settings_file, connector = setup_database
    settings_file.write_text(f"DATABASE_URL={DUMMY_URL}\n", encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", value)
    with pytest.raises(database.DatabaseConfigurationError, match="DATABASE_URL is required"):
        database.connect_database()
    connector.assert_not_called()


@pytest.mark.parametrize("contents", [None, "OTHER_SETTING=example\n", "DATABASE_URL=\n"])
def test_missing_or_empty_file_setting_stops_before_connection(setup_database, contents):
    settings_file, connector = setup_database
    if contents is not None:
        settings_file.write_text(contents, encoding="utf-8")
    with pytest.raises(database.DatabaseConfigurationError):
        database.connect_database()
    connector.assert_not_called()


def test_unreadable_settings_produce_no_private_error_details(setup_database, monkeypatch):
    settings_file, connector = setup_database
    monkeypatch.setattr(database, "dotenv_values", Mock(side_effect=OSError(DUMMY_URL)))
    with pytest.raises(database.DatabaseConfigurationError) as caught:
        database.connect_database()
    assert DUMMY_URL not in "".join(traceback.format_exception(caught.value))
    connector.assert_not_called()


@pytest.mark.parametrize("error_type", [psycopg.OperationalError, psycopg.ProgrammingError])
def test_driver_failure_is_sanitized_and_not_retried(setup_database, monkeypatch, error_type):
    settings_file, connector = setup_database
    monkeypatch.setenv("DATABASE_URL", DUMMY_URL)
    connector.side_effect = error_type(f"Private driver details: {DUMMY_URL}")
    with pytest.raises(database.DatabaseConnectionError) as caught:
        database.connect_database()
    assert str(caught.value) == "PostgreSQL connection failed."
    assert DUMMY_URL not in "".join(traceback.format_exception(caught.value))
    assert connector.call_count == 1
