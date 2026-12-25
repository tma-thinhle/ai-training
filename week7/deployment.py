"""Run an approved release against the local Compose environment."""

import argparse
import json
import os
import re
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

from .release_check import check

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Release:
    commit: str
    image_id: str
    schema: str
    checks_passed: bool
    ai_changed: bool
    live_evaluation: str
    base: str

    def validate(self):
        if not re.fullmatch(r"[0-9a-f]{40}", self.commit) or not re.fullmatch(r"[0-9a-f]{40}", self.base) or not re.fullmatch(r"[0-9a-f]{64}", self.schema):
            raise ValueError("Release requires the full commit and schema identifiers.")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.image_id) or self.checks_passed is not True:
            raise ValueError("Release requires a verified image and passing regression checks.")
        if self.ai_changed is not False and self.live_evaluation != "passed":
            raise ValueError("A passing live evaluation is required for this release.")

    @property
    def image(self):
        return "week7-reporting:" + self.commit


@contextmanager
def exclusive(lock_path):
    lock_path.touch(exist_ok=True)
    with lock_path.open("r+b") as handle:
        if os.name == "nt":
            import msvcrt

            def lock():
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

            def unlock():
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            def lock():
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def unlock():
                fcntl.flock(handle, fcntl.LOCK_UN)
        try:
            lock()
        except OSError as error:
            try:
                active = json.loads(lock_path.with_name("deployment.json").read_text(encoding="utf-8"))["release"]
            except (OSError, ValueError, KeyError):
                active = "starting"
            raise ValueError(f"Another deployment is in progress ({active}).") from error
        try:
            yield
        finally:
            unlock()


def write_state(path, **state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def deploy(candidate, runtime, state_dir):
    candidate.validate()
    state_dir.mkdir(parents=True, exist_ok=True)
    state_path = state_dir / "deployment.json"
    good_path = state_dir / "last-good.json"
    with exclusive(state_dir / "deployment.lock"):
        if state_path.exists() and json.loads(state_path.read_text(encoding="utf-8"))["phase"] in {"deploying", "intervention-required"}:
            raise ValueError("Verify the running version and database schema before clearing the interrupted deployment state.")
        previous = Release(**json.loads(good_path.read_text(encoding="utf-8"))) if good_path.exists() else None
        if previous is None and candidate.live_evaluation != "passed":
            raise ValueError("The first release requires a passing live evaluation.")
        if previous is not None and candidate.base != previous.commit:
            raise ValueError("Rebuild the candidate against the currently verified release.")
        schema_changed = previous is None or previous.schema != candidate.schema
        write_state(state_path, phase="deploying", release=candidate.commit)
        try:
            runtime.verify_image(candidate)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            write_state(state_path, phase="image-rejected", release=candidate.commit)
            raise ValueError("The verified image could not be found. Active services were not changed.") from error
        try:
            if schema_changed:
                runtime.prepare_database(candidate, fresh=previous is None)
            runtime.start(candidate)
            job = runtime.verify(candidate)
        except (OSError, ValueError, subprocess.SubprocessError, httpx.HTTPError) as error:
            if previous is None or schema_changed:
                write_state(state_path, phase="intervention-required", release=candidate.commit)
                raise ValueError("Release failed. No compatible previous release is recorded for automatic rollback.") from error
            try:
                runtime.verify_image(previous)
                runtime.start(previous)
                runtime.verify(previous)
            except (OSError, ValueError, subprocess.SubprocessError, httpx.HTTPError) as rollback_error:
                write_state(state_path, phase="intervention-required", release=candidate.commit)
                raise ValueError("Release failed and the previous version could not be verified.") from rollback_error
            write_state(state_path, phase="rolled-back", release=candidate.commit, restored=previous.commit)
            raise ValueError("Release failed. The previous version was restored and verified.") from error
        write_state(good_path, **vars(candidate))
        write_state(state_path, phase="verified", release=candidate.commit, job=job)
    return job


class ComposeRuntime:
    def __init__(self, base_url="http://127.0.0.1:8007"):
        self.base_url = base_url
        self.requester = os.environ.get("WEEK7_RELEASE_REQUESTER_PASSWORD")
        self.reviewer = os.environ.get("WEEK7_RELEASE_REVIEWER_PASSWORD")
        if not self.requester or not self.reviewer or self.requester == self.reviewer:
            raise ValueError("Supply distinct release account passwords before deploying.")

    def command(self, release, *args):
        env = {**os.environ, "WEEK7_IMAGE": release.image, "WEEK7_RELEASE": release.commit, "WEEK7_LOCAL_AUTH_MODE": "accounts"}
        subprocess.run(["docker", "compose", "-f", "week7/compose.local.yml", *args], cwd=ROOT, env=env, check=True)

    def verify_image(self, release):
        identifier = subprocess.check_output(["docker", "image", "inspect", "--format={{.Id}}", release.image], text=True).strip()
        if identifier != release.image_id:
            raise ValueError("The local image no longer matches the verified release image.")

    def prepare_database(self, release, *, fresh):
        self.command(release, "up", "-d", "--wait", "db")
        self.command(release, "run", "--rm", "--no-deps", "setup", "python", "-m", "week7.setup", "init")
        if fresh:
            self.command(release, "run", "--rm", "--no-deps", "setup", "python", "-m", "week7.setup", "seed")

    def start(self, release):
        self.command(release, "up", "-d", "--no-build", "--no-deps", "--wait", "--wait-timeout", "60", "jira", "api", "worker")

    def verify(self, release):
        with httpx.Client(base_url=self.base_url, timeout=6, trust_env=False) as client:
            for _ in range(30):
                try:
                    ready = client.get("/readyz")
                    if ready.is_success and ready.json().get("release") == release.commit:
                        return check(client, self.requester, self.reviewer)
                except httpx.RequestError:
                    pass
                time.sleep(1)
        raise ValueError("The local API did not become ready.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--state-dir", type=Path, default=ROOT / "week7/.runtime")
    args = parser.parse_args()
    try:
        release = Release(**json.loads(args.artifact.read_text(encoding="utf-8")))
        job = deploy(release, ComposeRuntime(), args.state_dir)
    except (OSError, ValueError, TypeError) as error:
        raise SystemExit(f"Deployment stopped: {error}") from None
    print(f"Release {release.commit} verified by job {job}.")


if __name__ == "__main__":
    main()
