"""Inspect local operational conditions and emit notification transitions."""

import argparse
import json
import time
from pathlib import Path

import psycopg

from week7.db import connect
from week7.settings import settings

from .deployment import ROOT, write_state


def conditions(db, *, stalled_seconds, failure_window_seconds, repeated_failures):
    row = db.execute(
        """SELECT
            EXISTS (SELECT 1 FROM report_jobs WHERE status='queued'
                AND created < now()-make_interval(secs => %(stalled)s))
            AND NOT EXISTS (SELECT 1 FROM report_jobs WHERE
                GREATEST(started,finished) >= now()-make_interval(secs => %(stalled)s)) AS queue_stalled,
            EXISTS (SELECT 1 FROM report_jobs WHERE error_code='model_credentials_rejected'
                AND finished >= now()-make_interval(secs => %(window)s)) AS model_credentials_rejected,
            (SELECT count(*) FROM report_jobs WHERE status='failed'
                AND finished >= now()-make_interval(secs => %(window)s)) >= %(repeated)s AS repeated_job_failures""",
        {"stalled": stalled_seconds, "window": failure_window_seconds, "repeated": repeated_failures},
    ).fetchone()
    return {condition for condition, active in row.items() if active}


def inspect(cfg, deployment_path, *, stalled_seconds, failure_window_seconds, repeated_failures):
    try:
        with connect(cfg) as db:
            active = conditions(
                db, stalled_seconds=stalled_seconds, failure_window_seconds=failure_window_seconds,
                repeated_failures=repeated_failures,
            )
    except psycopg.Error:
        active = {"database_unavailable"}
    if deployment_path.exists():
        deployment = json.loads(deployment_path.read_text(encoding="utf-8"))
        if deployment["phase"] in {"rolled-back", "intervention-required", "image-rejected"}:
            active.add("deployment_failed")
    return active


def notify(state_file, active):
    last = set(json.loads(state_file.read_text(encoding="utf-8"))["active"]) if state_file.exists() else set()
    for code in sorted(active - last):
        print(json.dumps({"notification": code, "state": "active"}), flush=True)
    for code in sorted(last - active):
        print(json.dumps({"notification": code, "state": "resolved"}), flush=True)
    write_state(state_file, active=sorted(active))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=ROOT / "week7/.runtime")
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--stalled-seconds", type=int, default=180)
    parser.add_argument("--failure-window", type=int, default=300)
    parser.add_argument("--repeated-failures", type=int, default=3)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if min(args.interval, args.stalled_seconds, args.failure_window) <= 0 or args.repeated_failures < 2:
        parser.error("Use positive timing values and at least two failures for a recurring alert.")
    args.state_dir.mkdir(parents=True, exist_ok=True)
    cfg = settings()
    while True:
        active = inspect(cfg, args.state_dir / "deployment.json", stalled_seconds=args.stalled_seconds,
                         failure_window_seconds=args.failure_window, repeated_failures=args.repeated_failures)
        notify(args.state_dir / "alerts.json", active)
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
