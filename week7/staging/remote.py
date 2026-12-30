"""Send version-controlled staging files and invoke the host over SSM."""

import argparse
import base64
import io
import json
import os
import shlex
import subprocess
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

SERVICE = """[Unit]
Description=Publish Week 7 queue telemetry
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/week7/host.py probe
"""
TIMER = """[Unit]
Description=Probe the report queue every minute
[Timer]
OnActiveSec=15s
OnUnitActiveSec=60s
[Install]
WantedBy=timers.target
"""


def bundle(config):
    files = {name: (HERE / name).read_bytes() for name in (
        "host.py", "compose.yml", "compose.aws.yml", "Caddyfile",
    )}
    files.update({
        "config.json": json.dumps(config).encode(), "week7-probe.service": SERVICE.encode(),
        "week7-probe.timer": TIMER.encode(),
    })
    body = io.BytesIO()
    with tarfile.open(fileobj=body, mode="w:gz") as archive:
        for name, payload in files.items():
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(payload), 0o600
            archive.addfile(entry, io.BytesIO(payload))
    return base64.b64encode(body.getvalue()).decode()


def commands(config, action, image=None, commit=None, recover=None):
    statements = [
        "set -eu",
        "for i in $(seq 1 60); do test -f /opt/week7/bootstrap-ready && break; sleep 5; done",
        "test -f /opt/week7/bootstrap-ready",
    ]
    if action == "deploy":
        statements += [
            f"printf %s {shlex.quote(bundle(config))} | base64 -d | tar xzf - -C /opt/week7",
            "install -m 0644 /opt/week7/week7-probe.* /etc/systemd/system/",
            "systemctl daemon-reload",
        ]
    command = ["python3", "/opt/week7/host.py", action]
    for name, value in (("image", image), ("commit", commit), ("recover", recover)):
        if value:
            command += ["--" + name, value]
    statements.append(shlex.join(command))
    if action == "deploy":
        statements.append("systemctl enable --now week7-probe.timer")
    return statements


def aws(region, *args):
    return json.loads(subprocess.check_output(["aws", "--region", region, *args, "--output", "json"], text=True))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("deploy", "rotate", "verify"))
    cli.add_argument("--image")
    cli.add_argument("--commit")
    cli.add_argument("--recover")
    args = cli.parse_args()
    config = json.loads(os.environ["WEEK7_STAGE_CONFIG"])
    params = json.dumps({"commands": commands(config, args.action, args.image, args.commit, args.recover),
                         "executionTimeout": ["900"]})
    region = config["region"]
    result = aws(region, "ssm", "send-command", "--instance-ids", config["host"], "--document-name",
                 "AWS-RunShellScript", "--timeout-seconds", "300", "--parameters", params)
    command_id = result["Command"]["CommandId"]
    for _ in range(250):
        time.sleep(5)
        try:
            invocation = aws(region, "ssm", "get-command-invocation", "--command-id", command_id,
                             "--instance-id", config["host"])
        except subprocess.CalledProcessError:
            continue
        status = invocation["Status"]
        if status in {"Pending", "InProgress", "Delayed", "Cancelling"}:
            continue
        print(invocation.get("StandardOutputContent", ""))
        if status != "Success":
            raise SystemExit(f"SSM command {command_id} failed ({status}). Inspect staging host diagnostics.")
        return
    raise SystemExit(f"Timed out waiting for SSM command {command_id}.")


if __name__ == "__main__":
    main()
