import base64
import io
import json
import tarfile
from pathlib import Path
from unittest.mock import Mock

import pytest

from week7.staging import host, remote


OLD = {"image": "old", "commit": "old", "schema": "schema-1"}
NEW = {"image": "new", "commit": "new", "schema": "schema-2"}
FIX = {"image": "fixed", "commit": "fixed", "schema": "schema-2"}


def runtime(tmp_path, previous=OLD):
    (tmp_path / "config.json").write_text('{"region": "us-east-1"}')
    stage = host.Host(tmp_path)
    stage.save("last-good", **previous)
    stage.provision = Mock()
    stage.start = Mock()
    stage.compose = Mock()
    return stage


def test_schema_failure_stops_and_roll_forward_preserves_database(tmp_path):
    stage = runtime(tmp_path)
    stage.start.side_effect = [ValueError("unhealthy"), None]
    with pytest.raises(ValueError, match="unhealthy"):
        stage.deploy(NEW, None)
    assert stage.state("deployment") == {"phase": "intervention-required", "commit": "new"}
    assert stage.state("last-good") == OLD
    stage.start.assert_called_once_with(NEW)
    stage.compose.assert_called_once_with("stop", "api", "worker")

    with pytest.raises(ValueError, match="authorize roll forward"):
        stage.deploy(FIX, None)
    stage.deploy(FIX, "new")
    assert stage.state("last-good") == FIX
    assert stage.state("deployment")["phase"] == "verified"


def test_same_schema_failure_restores_last_good(tmp_path):
    stage = runtime(tmp_path)
    stage.start.side_effect = [ValueError("unhealthy"), None]
    with pytest.raises(ValueError, match="unhealthy"):
        stage.deploy({**NEW, "schema": OLD["schema"]}, None)
    assert stage.start.call_args.args == (OLD,)
    stage.provision.assert_not_called()
    stage.compose.assert_not_called()
    assert stage.state("deployment")["phase"] == "rolled-back"


def test_remote_bundle_contains_config_and_independent_monitor():
    config = {"site": "reporting.example.test", "runtime_secret": "reference"}
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(remote.bundle(config)))) as content:
        assert json.load(content.extractfile("config.json")) == config
        assert b"host.py probe" in content.extractfile("week7-probe.service").read()
    assert "systemctl enable --now week7-probe.timer" in remote.commands(config, "deploy")


def test_cloud_boundary_and_teardown_contract():
    stack = json.loads((Path(host.__file__).parent / "stack.json").read_text())["Resources"]
    assert not stack["Database"]["Properties"]["PubliclyAccessible"]
    assert stack["Database"]["DeletionPolicy"] == "Delete"
    assert stack["Images"]["Properties"]["EmptyOnDelete"]
    rules = stack["HostGroup"]["Properties"]["SecurityGroupIngress"]
    assert {rule["FromPort"] for rule in rules} == {80, 443}
    role = stack["DeployRole"]["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]
    assert role["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"]["Fn::Sub"].endswith(
        ":environment:week7-staging"
    )


def test_environment_values_do_not_allow_executable_content():
    with pytest.raises(ValueError, match="environment"):
        host.env_text({"X": "secret\nOVERRIDE=yes"})


def test_queue_probe_publishes_age_and_keeps_job_id_in_logs(tmp_path, monkeypatch, capsys):
    stage = runtime(tmp_path)
    stage.cfg["stack"] = "week7-demo-training"
    stage.compose.return_value = '{"oldest_job":"test-job","wait_seconds":200}'
    publish = Mock()
    monkeypatch.setattr(host, "aws", publish)
    stage.probe()
    assert json.loads(capsys.readouterr().out)["oldest_job"] == "test-job"
    publish.assert_called_once_with(
        "cloudwatch", "put-metric-data", "--namespace", "Week7/Staging",
        "--metric-name", "OldestQueuedSeconds", "--dimensions", "Stack=week7-demo-training",
        "--value", "200", "--unit", "Seconds",
    )
