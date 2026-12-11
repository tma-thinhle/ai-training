from week4 import benchmark
from week4.infra import database, timing


def test_nearest_rank_uses_the_19th_of_20_samples_for_p95():
    values = [milliseconds * 1_000_000 for milliseconds in reversed(range(1, 21))]
    assert benchmark.percentiles_ms(values) == (10, 19)
    assert benchmark.percentiles_ms(values[:5]) == (18, 20)


def test_preview_requires_no_token_or_request(monkeypatch, capsys):
    monkeypatch.delenv("WEEK4_BEARER_TOKEN", raising=False)

    def unexpected_client(*args, **kwargs):
        raise AssertionError("Preview attempted to start the application client.")

    monkeypatch.setattr(benchmark, "TestClient", unexpected_client)
    assert benchmark.main(["--case", "RAG-01", "--samples", "3"]) == 0
    assert "at most 6 provider calls" in capsys.readouterr().out


def test_database_connection_time_is_accumulated_within_one_sample(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example")
    monkeypatch.setattr(database.psycopg, "connect", lambda *args, **kwargs: object())
    clock = iter((0, 5, 10, 20, 30, 40))
    monkeypatch.setattr(timing, "perf_counter_ns", lambda: next(clock))

    with timing.capture() as first:
        database.connect_database()
        database.connect_database()
    database.connect_database()
    with timing.capture() as second:
        database.connect_database()

    assert first == {"db_connect": 15}
    assert second == {"db_connect": 10}
