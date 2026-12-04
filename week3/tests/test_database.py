"""Check connection configuration and schema context handling with stand-ins."""

from unittest.mock import MagicMock, Mock

import pytest
from psycopg import OperationalError, ProgrammingError

from week3 import storage

EXAMPLE_URL = "postgresql://example:placeholder@database.invalid:5432/example"


def replace_connector(monkeypatch):
    connector = Mock()
    loader = Mock()
    monkeypatch.setattr(storage.psycopg, "connect", connector)
    monkeypatch.setattr(storage, "load_dotenv", loader)
    return connector, loader


def test_missing_database_url_fails_before_connecting(monkeypatch):
    connector, loader = replace_connector(monkeypatch)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValueError, match="DATABASE_URL is not configured"):
        storage.connect_database()

    connector.assert_not_called()


def test_blank_database_url_fails_before_connecting(monkeypatch):
    connector, loader = replace_connector(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", " \t ")

    with pytest.raises(ValueError, match="DATABASE_URL is not configured"):
        storage.connect_database()

    connector.assert_not_called()


def test_environment_url_timeout_and_transaction_mode_reach_connector(monkeypatch):
    connector, loader = replace_connector(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", f"  {EXAMPLE_URL}  ")

    connection = storage.connect_database()

    assert connection is connector.return_value
    assert storage.CONFIG_PATH == storage.SCHEMA_PATH.resolve().parents[1] / ".env"
    loader.assert_called_once_with(storage.CONFIG_PATH, override=False)
    connector.assert_called_once_with(EXAMPLE_URL, connect_timeout=5, autocommit=False)


def test_configuration_is_loaded_before_reading_database_url(monkeypatch):
    connector, loader = replace_connector(monkeypatch)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    def supply_local_configuration(path, override):
        monkeypatch.setenv("DATABASE_URL", EXAMPLE_URL)

    loader.side_effect = supply_local_configuration

    storage.connect_database()

    connector.assert_called_once_with(EXAMPLE_URL, connect_timeout=5, autocommit=False)


def test_connection_failure_propagates_to_caller(monkeypatch):
    connector, loader = replace_connector(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", EXAMPLE_URL)
    error = OperationalError("Simulated connection failure")
    connector.side_effect = error

    with pytest.raises(OperationalError) as raised:
        storage.connect_database()

    assert raised.value is error


def test_schema_success_exits_connection_context_normally(monkeypatch):
    context = MagicMock()
    connection = context.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(storage, "connect_database", Mock(return_value=context))

    storage.initialize_database()

    cursor.execute.assert_called_once_with(storage.SCHEMA_PATH.read_text(encoding="utf-8"))
    connection.cursor.return_value.__exit__.assert_called_once_with(None, None, None)
    context.__exit__.assert_called_once_with(None, None, None)


def test_schema_error_reaches_connection_context_and_caller(monkeypatch):
    context = MagicMock()
    connection = context.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    error = ProgrammingError("Simulated schema error")
    cursor.execute.side_effect = error
    monkeypatch.setattr(storage, "connect_database", Mock(return_value=context))

    with pytest.raises(ProgrammingError) as raised:
        storage.initialize_database()

    assert raised.value is error
    error_type, error_value, traceback = context.__exit__.call_args.args
    assert error_type is ProgrammingError
    assert error_value is error
    assert traceback is not None


def test_missing_schema_file_fails_before_opening_connection(monkeypatch, tmp_path):
    connector = Mock()
    monkeypatch.setattr(storage, "connect_database", connector)
    monkeypatch.setattr(storage, "SCHEMA_PATH", tmp_path / "missing.sql")

    with pytest.raises(FileNotFoundError):
        storage.initialize_database()

    connector.assert_not_called()
