"""Build a local release artifact from a clean, verified commit."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

from .deployment import ROOT, Release


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def affects_ai(paths):
    return any(
        path.startswith(("data/documents/", "data/jira/", "data/evaluation/", "week7/documents/", "week7/jira/"))
        or path in {
            "week7/provider.py", "week7/settings.py", "week7/reporting/draft.py", "week7/reporting/models.py",
            "week7/reporting/workflow.py", "week7/requirements.txt", "week7/model_budget.py", "week7/mock_jira.py",
        }
        for path in paths
    )


def python(*args, env=None):
    subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env, check=True)


def verify_regressions(output):
    from week7.db import connect, init
    from week7.settings import settings

    config = settings(test=True)
    with connect(config) as db:
        init(db)
    junit = output / "regression.xml"
    python("-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}", "week7/tests")
    if any(int(suite.get("skipped", "0")) for suite in ET.parse(junit).getroot().iter("testsuite")):
        raise ValueError("Required regressions cannot be skipped when building a verified candidate.")


def evaluate_live(output):
    from week7.settings import settings

    base = settings()
    dsn = os.environ.get("WEEK7_EVAL_DATABASE_URL", "")
    ledger = base.budget_dsn or base.dsn
    if (not dsn or not ledger or conninfo_to_dict(dsn).get("dbname") != "week7_eval"
            or conninfo_to_dict(ledger).get("dbname") == "week7_eval" or base.daily_microusd <= 0 or base.evaluation_microusd <= 0):
        raise ValueError("Live evaluation needs the disposable week7_eval database and a separate shared spending ledger.")
    env = {
        **os.environ, "WEEK7_AUTH_MODE": "demo", "WEEK7_DATABASE_URL": dsn,
        "WEEK7_BUDGET_DATABASE_URL": ledger, "WEEK7_SPEND_CATEGORY": "evaluation", "WEEK7_MAX_QUEUED": "0",
    }
    for step in ("init", "seed", "index"):
        python("-m", "week7.setup", step, env=env)
    python("-m", "week7.evaluation.workflow", "--output", str(output / "live-evaluation"), env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Previously verified release commit used to detect AI changes")
    parser.add_argument("--output", type=Path, default=ROOT / "week7/.runtime" / datetime.now(UTC).strftime("candidate-%Y%m%dT%H%M%S"))
    parser.add_argument("--live", action="store_true", help="Explicitly run the paid live workflow evaluation")
    args = parser.parse_args()
    try:
        if git("status", "--porcelain"):
            raise ValueError("Use a clean checkout so the candidate image matches its commit.")
        commit = git("rev-parse", "HEAD")
        base = git("rev-parse", "--verify", args.base + "^{commit}")
        ai_changed = affects_ai(git("diff", "--name-only", base, commit, "--").splitlines())
        args.output = args.output.resolve()
        if args.output.exists() and any(args.output.iterdir()):
            raise ValueError("Use a fresh output directory to preserve prior verification evidence.")
        args.output.mkdir(parents=True, exist_ok=True)
        artifact_path = args.output / "release.json"
        verify_regressions(args.output)
        if ai_changed and not args.live:
            raise ValueError("This commit changes AI behavior. No release artifact was created without a live evaluation.")
        if args.live:
            evaluate_live(args.output)
        image = "week7-reporting:" + commit
        subprocess.run(["docker", "build", "-f", "week7/Dockerfile", "-t", image, "."], cwd=ROOT, check=True)
        image_id = subprocess.check_output(["docker", "image", "inspect", "--format={{.Id}}", image], text=True).strip()
        release = Release(commit, image_id, hashlib.sha256((ROOT / "week7/schema.sql").read_bytes()).hexdigest(),
                          True, ai_changed, "passed" if args.live else "not-required", base)
        release.validate()
        artifact_path.write_text(json.dumps(vars(release), indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Candidate blocked: {error}") from None
    print(artifact_path)


if __name__ == "__main__":
    main()
