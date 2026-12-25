"""Exercise the HTTP release workflow using the dedicated synthetic accounts."""

import argparse
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .release_fixture import ISSUE, PROJECT, REQUESTER, REVIEWER, SPRINT


def check(client, requester_password, reviewer_password, *, wait_seconds=120):
    requester = (REQUESTER, requester_password)
    reviewer = (REVIEWER, reviewer_password)

    def request(method, path, auth, expected=200, **kwargs):
        response = client.request(method, path, auth=auth, **kwargs)
        if response.status_code != expected:
            raise ValueError(f"{method} {path} returned {response.status_code}, expected {expected}.")
        return response.json()

    request("GET", "/api/me", None, 401)
    for credentials, role in ((requester, "member"), (reviewer, "pm")):
        identity = request("GET", "/api/me", credentials)
        if identity != {"actor": credentials[0], "projects": [{"project_id": PROJECT, "role": role}]}:
            raise ValueError("Release check identity is not restricted to its designated project role.")
    job = request(
        "POST", "/api/reports", requester, 202, json={"project_id": PROJECT, "sprint_id": SPRINT},
        headers={"Idempotency-Key": str(uuid4())},
    )
    job_path = f"/api/jobs/{job['job_id']}"
    deadline = time.monotonic() + wait_seconds
    while job["status"] not in {"ready", "failed"}:
        if time.monotonic() >= deadline:
            raise ValueError(f"Release check job {job['job_id']} did not finish before the deadline.")
        time.sleep(1)
        job = request("GET", job_path, requester)
    if job["status"] != "ready" or not job["report_id"]:
        raise ValueError(f"Release check job {job['job_id']} failed.")
    path = "/api/reports/" + job["report_id"]
    report = request("GET", path, requester)
    if not report["complete"] or f"jira:{ISSUE['issue_key']}" not in report["evidence"] or not any(
        source.startswith("doc:") and value.get("project_id") == PROJECT
        for source, value in report["evidence"].items()
    ):
        raise ValueError("Release check did not collect both Jira and indexed document evidence.")
    revision = {"expected_revision": report["revision"]}
    request("POST", path + "/send", reviewer, 409, json=revision)
    request("POST", path + "/submit", requester, json=revision)
    request("POST", path + "/approve", requester, 403, json=revision)
    request("POST", path + "/approve", reviewer, json=revision)
    sent = request("POST", path + "/send", reviewer, json=revision)
    if sent["state"] != "sent" or not sent["receipt"] or sent["receipt"]["revision"] != report["revision"]:
        raise ValueError("Release check did not record delivery for the approved revision.")
    return job["job_id"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base_url")
    parser.add_argument("--wait-seconds", type=int, default=120)
    args = parser.parse_args()
    url = urlsplit(args.base_url)
    if not url.hostname or url.username is not None or not (
        url.scheme == "https" or (url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"})
    ):
        parser.error("Use an HTTPS address or an HTTP loopback address.")
    requester = os.environ.get("WEEK7_RELEASE_REQUESTER_PASSWORD")
    reviewer = os.environ.get("WEEK7_RELEASE_REVIEWER_PASSWORD")
    if not requester or not reviewer or requester == reviewer:
        parser.error("Supply distinct release-check account passwords through environment variables.")
    try:
        with httpx.Client(base_url=args.base_url, timeout=6, trust_env=False) as client:
            job_id = check(client, requester, reviewer, wait_seconds=args.wait_seconds)
    except (ValueError, httpx.HTTPError) as error:
        raise SystemExit(f"Release check failed ({type(error).__name__}): {error}") from None
    print(f"Release check passed for job {job_id}.")


if __name__ == "__main__":
    main()
