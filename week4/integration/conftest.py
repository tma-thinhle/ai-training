"""Nothing connects until both the CLI opt-in and dedicated test URL are supplied."""

import pytest

from week4.infra import provider
from week4.integration.support import IntegrationDatabase, TestDatabaseError, test_database_url


def pytest_addoption(parser):
    parser.addoption("--week4-postgres", action="store_true", default=False,
                     help="Allow Week 4 writes in a fresh w4_test_* database schema")


@pytest.fixture
def postgres_database(request, monkeypatch):
    if not request.config.getoption("--week4-postgres"):
        pytest.skip("Live PostgreSQL verification is opt-in: --week4-postgres and a dedicated test URL.")
    try:
        database = IntegrationDatabase(test_database_url(True))
    except TestDatabaseError as error:
        pytest.fail(str(error), pytrace=False)
    # Any accidental provider setup fails locally before reading a key or sending a request.
    def forbidden(*args, **kwargs):
        raise AssertionError("PostgreSQL integration checks must not construct a model client.")
    monkeypatch.setattr(provider, "create_client", forbidden)
    monkeypatch.setattr(provider, "load_settings", forbidden)
    try:
        database.setup()
        database.seed()
        yield database
    finally:
        database.cleanup()
