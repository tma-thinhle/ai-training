import signal
from types import SimpleNamespace

from week7 import worker


def test_shutdown_finishes_current_job_without_claiming_another(monkeypatch):
    handlers = {}
    steps = []

    def run_next(_config):
        steps.append("claimed")
        handlers[signal.SIGTERM](signal.SIGTERM, None)
        steps.append("finished")
        return True

    monkeypatch.setattr(worker, "settings", lambda: SimpleNamespace(dsn="test"))
    monkeypatch.setattr(worker.signal, "signal", handlers.__setitem__)
    monkeypatch.setattr(worker, "run_next", run_next)

    worker.main()

    assert steps == ["claimed", "finished"]
