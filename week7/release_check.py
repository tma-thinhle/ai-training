"""Exercise the HTTP release workflow using the dedicated synthetic accounts."""

import argparse
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .release_fixture import ISSUE, PROJECT, REQUESTER, REVIEWER, SPRINT


def login_headers(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    if response.status_code != 200:
        raise ValueError(f"Release sign-in for {username} returned {response.status_code}.")
    # Release automation uses a short-lived access token and no browser refresh cookie.
    client.cookies.clear()
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def check(client, requester_password, reviewer_password, *, wait_seconds=120, expected_release=None,
          project=PROJECT, sprint=SPRINT, requester_actor=REQUESTER, reviewer_actor=REVIEWER):
    def request(method, path, auth, expected=200, *, headers=None, **kwargs):
        response = client.request(method, path, headers={**(auth or {}), **(headers or {})}, **kwargs)
        if response.status_code != expected:
            raise ValueError(f"{method} {path} returned {response.status_code}, expected {expected}.")
        return response.json()

    if expected_release:
        deadline = time.monotonic() + 90
        while True:
            try:
                ready = client.get("/readyz")
                if ready.is_success and ready.json().get("release") == expected_release:
                    break
            except (httpx.RequestError, ValueError):
                pass
            if time.monotonic() >= deadline:
                raise ValueError("The expected release did not become ready.")
            time.sleep(2)
    request("GET", "/api/me", None, 401)
    requester = login_headers(client, requester_actor, requester_password)
    reviewer = None
    try:
        reviewer = login_headers(client, reviewer_actor, reviewer_password)
        return verify_report(request, requester, reviewer, wait_seconds, project, sprint, requester_actor, reviewer_actor)
    finally:
        for credentials in (requester, reviewer):
            if credentials:
                client.post("/api/auth/logout", headers=credentials, json={})


def verify_report(request, requester, reviewer, wait_seconds, project, sprint, requester_actor, reviewer_actor):
    for actor, credentials, role in ((requester_actor, requester, "member"), (reviewer_actor, reviewer, "pm")):
        identity = request("GET", "/api/me", credentials)
        projects = identity["projects"]
        expected = {"project_id": project, "role": role}
        permitted = [expected]
        if project != PROJECT and role == "member":
            permitted.append({"project_id": project, "role": "pm"})
        if identity["actor"] != actor or not any(item in projects for item in permitted) or (
            project == PROJECT and projects != [expected]
        ):
            raise ValueError("Release check identity lacks its designated project role.")
    job = request(
        "POST", "/api/reports", requester, 202, json={"project_id": project, "sprint_id": sprint},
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
    evidence = report["evidence"]
    jira = f"jira:{ISSUE['issue_key']}" in evidence if project == PROJECT else any(
        source.startswith(f"jira:{project}-") for source in evidence
    )
    if not report["complete"] or not jira or not any(
        source.startswith("doc:") and value.get("project_id") == project
        for source, value in report["evidence"].items()
    ):
        raise ValueError("Release check did not collect both Jira and indexed document evidence.")
    if project != PROJECT:
        trace = request("GET", f"/api/runs/{job['run_id']}", requester)
        if not any(
            step["name"] == "draft" and (step.get("usage") or {}).get("actual_output", 0) > 0
            for step in trace["steps"]
        ):
            raise ValueError("Live report did not record model output token usage.")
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
    parser.add_argument("--expected-release")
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
            job_id = check(client, requester, reviewer, wait_seconds=args.wait_seconds,
                           expected_release=args.expected_release)
    except (ValueError, httpx.HTTPError) as error:
        raise SystemExit(f"Release check failed ({type(error).__name__}): {error}") from None
    print(f"Release check passed for job {job_id}.")


if __name__ == "__main__":
    main()
