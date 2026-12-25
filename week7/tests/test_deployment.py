import json
from dataclasses import replace

import pytest

from week7.candidate import affects_ai
from week7.deployment import Release, deploy, exclusive
from week7.operations import notify


FIRST = Release("a" * 40, "sha256:" + "1" * 64, "2" * 64, True, True, "passed", "0" * 40)
NEXT = replace(FIRST, commit="b" * 40, image_id="sha256:" + "3" * 64,
               ai_changed=False, live_evaluation="not-required", base=FIRST.commit)


class Runtime:
    def __init__(self, failed_release=None, bad_restore=False):
        self.events = []
        self.failed_release = failed_release
        self.bad_restore = bad_restore

    def verify_image(self, release):
        self.events.append(("image", release.commit))

    def prepare_database(self, release, *, fresh):
        self.events.append(("schema", release.commit, fresh))

    def start(self, release):
        self.events.append(("start", release.commit))

    def verify(self, release):
        self.events.append(("check", release.commit))
        if release.commit == self.failed_release or self.bad_restore:
            raise ValueError("Injected release check failure")
        return "verified-job"


def state(path):
    return json.loads((path / "deployment.json").read_text())


def test_same_schema_failed_release_restores_and_verifies_last_good(tmp_path):
    assert deploy(FIRST, Runtime(), tmp_path) == "verified-job"
    runtime = Runtime(failed_release=NEXT.commit)
    with pytest.raises(ValueError, match="previous version was restored"):
        deploy(NEXT, runtime, tmp_path)
    assert runtime.events == [
        ("image", NEXT.commit), ("start", NEXT.commit), ("check", NEXT.commit),
        ("image", FIRST.commit), ("start", FIRST.commit), ("check", FIRST.commit),
    ]
    assert state(tmp_path) == {"phase": "rolled-back", "release": NEXT.commit, "restored": FIRST.commit}


def test_schema_change_failure_and_failed_restore_require_intervention(tmp_path):
    deploy(FIRST, Runtime(), tmp_path)
    different_schema = replace(NEXT, schema="4" * 64)
    runtime = Runtime(failed_release=NEXT.commit)
    with pytest.raises(ValueError, match="compatible previous release"):
        deploy(different_schema, runtime, tmp_path)
    assert ("schema", NEXT.commit, False) in runtime.events
    assert ("start", FIRST.commit) not in runtime.events
    assert state(tmp_path)["phase"] == "intervention-required"
    with pytest.raises(ValueError, match="interrupted deployment"):
        deploy(NEXT, Runtime(), tmp_path)

    another = tmp_path / "another"
    deploy(FIRST, Runtime(), another)
    with pytest.raises(ValueError, match="could not be verified"):
        deploy(NEXT, Runtime(bad_restore=True), another)
    assert state(another)["phase"] == "intervention-required"


def test_release_lock_and_live_gate_block_before_switching_services(tmp_path):
    runtime = Runtime()
    with exclusive(tmp_path / "deployment.lock"):
        with pytest.raises(ValueError, match="Another deployment"):
            deploy(FIRST, runtime, tmp_path)
    with pytest.raises(ValueError, match="passing live evaluation"):
        deploy(replace(FIRST, live_evaluation="provider-unavailable"), runtime, tmp_path)
    assert runtime.events == []
    assert affects_ai(["week7/reporting/workflow.py"])
    assert not affects_ai(["week7/README.md", "week7/deployment.py"])


def test_operator_notifications_report_transitions_without_repeating(tmp_path, capsys):
    path = tmp_path / "alerts.json"
    notify(path, {"queue_stalled"})
    notify(path, {"queue_stalled"})
    notify(path, set())
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        {"notification": "queue_stalled", "state": "active"},
        {"notification": "queue_stalled", "state": "resolved"},
    ]
