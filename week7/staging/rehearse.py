"""Rehearse the staged failure paths on a dedicated local Compose project."""

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from week7.release_fixture import PROJECT, REQUESTER, REVIEWER, SPRINT

ROOT = Path(__file__).resolve().parents[2]
PROJECT_NAME = "week7-staging-rehearsal"
BASE_IMAGE = "week7-reporting:staging-rehearsal"
PASSWORDS = {REQUESTER: "rehearsal-requester-password", REVIEWER: "rehearsal-reviewer-password"}


def run(*args, capture=False):
    return subprocess.run(args, cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


class Rehearsal:
    def __init__(self, directory, image):
        self.directory = directory
        self.base_image = self.image = image
        self.port = 18707
        self.password = None
        self.tokens = {}
        self.overlay = directory / "override.json"
        self.configure("reporting")

    def configure(self, database):
        dsn = f"postgresql://local_reporting:local_reporting@db:5432/{database}"
        runtime_dsn = f"postgresql://week7_runtime:{self.password}@db:5432/{database}" if self.password else dsn
        services = {name: {"environment": {"WEEK7_DATABASE_URL": runtime_dsn}} for name in ("api", "worker")}
        services["api"]["environment"]["WEEK7_MAX_QUEUED"] = "2"
        services["setup"] = {"environment": {"WEEK7_DATABASE_URL": dsn}}
        self.overlay.write_text(json.dumps({"services": services}))

    def compose(self, *args, capture=False):
        os.environ["WEEK7_IMAGE"] = self.image
        os.environ["WEEK7_LOCAL_PORT"] = str(self.port)
        return run("docker", "compose", "-p", PROJECT_NAME, "-f", "week7/compose.local.yml",
                   "-f", str(self.overlay), *args, capture=capture)

    def sql(self, statement, database="reporting"):
        return self.compose("exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
                            "-U", "local_reporting", "-d", database, "-c", statement, capture=True).strip()

    def request(self, path, *, actor=REQUESTER, method="GET", body=None, expected=200):
        if actor not in self.tokens:
            login = Request(f"http://127.0.0.1:{self.port}/api/auth/login", method="POST",
                            headers={"Content-Type": "application/json"},
                            data=json.dumps({"username": actor, "password": PASSWORDS[actor]}).encode())
            with urlopen(login, timeout=5) as response:
                self.tokens[actor] = json.load(response)["access_token"]
        request = Request(f"http://127.0.0.1:{self.port}" + path, method=method,
                          headers={"Authorization": "Bearer " + self.tokens[actor], "Content-Type": "application/json",
                                   "Idempotency-Key": str(uuid4())},
                          data=json.dumps(body).encode() if body is not None else None)
        try:
            with urlopen(request, timeout=5) as response:
                assert response.status == expected
                return json.load(response)
        except HTTPError as error:
            if error.code != expected:
                raise
            return None

    def queue(self):
        return self.request("/api/reports", method="POST", expected=202,
                            body={"project_id": PROJECT, "sprint_id": SPRINT})["job_id"]

    def ready(self, job_id):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            job = self.request("/api/jobs/" + job_id)
            if job["status"] == "ready":
                return "/api/reports/" + job["report_id"]
            if job["status"] == "failed":
                raise AssertionError("Report generation failed")
            time.sleep(1)
        raise AssertionError("Report did not finish")

    def approval(self, path):
        report = self.request(path)
        return [event for event in report["history"] if event["action"] == "approve"]

    def approve(self, path):
        payload = {"expected_revision": self.request(path)["revision"]}
        self.request(path + "/submit", method="POST", body=payload)
        self.request(path + "/approve", actor=REVIEWER, method="POST", body=payload)
        assert self.approval(path)

    def start(self):
        self.compose("up", "-d", "--no-deps", "--no-build", "--wait", "api", "worker", "jira")

    def provision(self, password, *, rotate=False):
        self.compose("run", "--rm", "--no-deps",
                     "-e", f"WEEK7_RUNTIME_PASSWORD={password}",
                     "-e", f"WEEK7_RELEASE_REQUESTER_PASSWORD={PASSWORDS[REQUESTER]}",
                     "-e", f"WEEK7_RELEASE_REVIEWER_PASSWORD={PASSWORDS[REVIEWER]}",
                     "setup", "python", "-m", "week7.staging.provision", *(["rotate"] if rotate else []))
        self.password = password
        self.configure("reporting")
        self.start()

    def rotate(self):
        previous = self.password
        self.provision("local-runtime-rehearsal-rotated", rotate=True)
        attempt = subprocess.run(
            ["docker", "compose", "-p", PROJECT_NAME, "-f", "week7/compose.local.yml",
             "exec", "-T", "-e", f"PGPASSWORD={previous}", "db", "psql",
             "-h", "db", "-U", "week7_runtime", "-d", "reporting", "-c", "SELECT 1"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert attempt.returncode and "password authentication failed" in attempt.stderr
        ddl = subprocess.run(
            ["docker", "compose", "-p", PROJECT_NAME, "-f", "week7/compose.local.yml",
             "exec", "-T", "-e", f"PGPASSWORD={self.password}", "db", "psql",
             "-h", "db", "-U", "week7_runtime", "-d", "reporting", "-v", "ON_ERROR_STOP=1",
             "-c", "BEGIN; ALTER TABLE week7.reports ADD COLUMN denied_rehearsal int; ROLLBACK;"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert ddl.returncode and "must be owner" in ddl.stderr
        report = self.ready(self.queue())
        self.approve(report)
        print("Credential rotation passed with the old password rejected", flush=True)
        return report

    def stalled_queue(self, existing_report):
        self.compose("stop", "worker")
        job = self.queue()
        second = self.queue()
        self.request("/api/reports", method="POST", expected=429,
                     body={"project_id": PROJECT, "sprint_id": SPRINT})
        assert self.sql("SELECT count(*) FROM week7.report_jobs WHERE status='queued'") == "2"
        assert self.approval(existing_report)
        sample = self.probe()
        assert sample["oldest_job"] == job and sample["wait_seconds"] >= 0
        assert self.request("/api/jobs/" + job)["status"] == "queued"
        self.compose("start", "worker")
        report = self.ready(job)
        self.ready(second)
        assert self.probe()["oldest_job"] is None
        self.approve(report)
        print(f"Queue recovery passed for job {job}", flush=True)
        return report

    def probe(self):
        return json.loads(self.compose("exec", "-T", "api", "python", "-m", "week7.staging.probe", capture=True))

    def migrate(self, report):
        before = self.approval(report)
        self.compose("stop", "worker")
        queued = self.queue()
        self.sql("ALTER TABLE week7.report_versions RENAME COLUMN title TO report_title")
        self.request(report, expected=503)
        version = ROOT / "week7/reporting/store.py"
        source = version.read_text(encoding="utf-8")
        source = source.replace("sections,editor,title)", "sections,editor,report_title)").replace(
            "warnings,sections,title FROM", "warnings,sections,report_title AS title FROM"
        )
        (self.directory / "store.py").write_text(source, encoding="utf-8")
        (self.directory / "Dockerfile").write_text(
            f"FROM {self.base_image}\nCOPY store.py /srv/reporting/week7/reporting/store.py\n"
        )
        self.image = "week7-reporting:staging-roll-forward"
        run("docker", "build", "-t", self.image, str(self.directory))
        self.start()
        assert self.approval(report) == before
        self.ready(queued)
        assert self.sql("SELECT count(*) FROM information_schema.columns WHERE table_schema='week7' "
                        "AND table_name='report_versions' AND column_name='report_title'") == "1"
        print("Roll forward preserved the existing approval and finished the original job", flush=True)

    def restore(self, report):
        before = self.approval(report)
        self.sql("CREATE DATABASE week7_recovered", database="postgres")
        self.compose("exec", "-T", "db", "sh", "-ec",
                     "pg_dump -U local_reporting -Fc reporting > /tmp/week7-rehearsal.dump && "
                     "pg_restore -U local_reporting --exit-on-error -d week7_recovered /tmp/week7-rehearsal.dump")
        self.configure("week7_recovered")
        self.tokens.clear()
        self.start()
        assert self.approval(report) == before
        fresh = self.ready(self.queue())
        assert any(source.startswith("doc:") for source in self.request(fresh)["evidence"])
        print("Restore passed against a fresh database with an existing approval and new retrieval", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true", help="Leave the dedicated rehearsal project for inspection")
    parser.add_argument("--image", help="Use an already built local image")
    args = parser.parse_args()
    if args.image and not re.fullmatch(r"[a-zA-Z0-9./:_@-]+", args.image):
        parser.error("Invalid Docker image reference.")
    with tempfile.TemporaryDirectory(prefix="week7-stage-") as folder:
        lab = Rehearsal(Path(folder), args.image or BASE_IMAGE)
        if lab.compose("ps", "-aq", capture=True).strip():
            raise SystemExit(f"Compose project {PROJECT_NAME} already exists; inspect it before rerunning.")
        try:
            if not args.image:
                run("docker", "build", "-f", "week7/Dockerfile", "-t", BASE_IMAGE, ".")
            else:
                run("docker", "image", "inspect", "--format={{.Id}}", args.image)
            lab.compose("up", "-d", "--no-build", "--wait")
            lab.provision("local-runtime-rehearsal-initial")
            existing_report = lab.rotate()
            report = lab.stalled_queue(existing_report)
            lab.migrate(report)
            lab.restore(report)
        finally:
            if not args.keep:
                lab.compose("down", "-v", "--remove-orphans")


if __name__ == "__main__":
    main()
