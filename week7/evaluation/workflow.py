"""Capture paid Week 7 workflow evidence through the application API."""

import argparse
import hashlib
import json
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from ..api import create_app
from ..db import connect
from ..provider import Provider
from ..reporting.models import Item
from ..settings import ROOT, settings
from ..worker import run_next

CASE_FILE = ROOT.parent / "data/evaluation/week6_workflow_cases.json"
CASES = json.loads(CASE_FILE.read_text(encoding="utf8"))


def jira_timeout(request):
    raise httpx.ReadTimeout("Injected Jira timeout")


def document_timeout(cfg, *args):
    with connect(cfg) as db:
        db.execute("SET LOCAL statement_timeout=5")
        db.execute("SELECT pg_sleep(0.1)")


class InvalidCitation(Provider):
    def compose(self, evidence):
        result = super().compose(evidence)
        return result.model_copy(
            update={
                "actions": [Item(text="Review readiness.", kind="proposal", refs=["doc:invalid"])]
            }
        )


def run_case(number, cfg, record):
    case = next(case for case in CASES if case["case"] == number)
    project, sprint = case["project"], case["sprint"]
    expected = case["expected"]
    pm = project.lower() + "-pm"
    author = "alpha-member" if project == "ALPHA" else pm
    options = {}
    if case.get("fault") == "jira_timeout":
        options["transport"] = httpx.MockTransport(jira_timeout)
    if case.get("fault") == "document_timeout":
        options["search"] = document_timeout
    if case.get("fault") == "invalid_citation":
        options["provider_factory"] = InvalidCitation

    steps = record["api"] = []
    with TestClient(create_app(cfg)) as client:

        def request(method, path, expected=200, actor=pm, **kwargs):
            resp = client.request(method, path, headers={"X-Demo-User": actor}, **kwargs)
            steps.append(
                {
                    "method": method,
                    "path": path,
                    "actor": actor,
                    "status": resp.status_code,
                    "expected": expected,
                }
            )
            if resp.status_code != expected:
                failure = resp.json()
                record["unexpected_response"] = failure
                run_id = (
                    failure.get("detail", {}).get("run_id")
                    if isinstance(failure.get("detail"), dict)
                    else None
                )
                if run_id:
                    saved = client.get("/api/runs/" + run_id, headers={"X-Demo-User": actor})
                    if saved.status_code == 200:
                        record["trace"] = saved.json()
            assert resp.status_code == expected, (
                f"{path} returned {resp.status_code}, expected {expected}"
            )
            return resp.json()

        start = time.monotonic()
        body = {"project_id": project, "sprint_id": sprint}
        job = request("POST", "/api/reports", 202, author, json=body)
        assert run_next(cfg, job_id=job["job_id"], **options), "Stop the external worker before running this evaluation."
        job = request("GET", "/api/jobs/" + job["job_id"], actor=author)
        assert job["status"] == ("failed" if expected["generation_status"] >= 400 else "ready")
        record["elapsed_ms"] = round((time.monotonic() - start) * 1000)
        run_id = job["run_id"]
        trace_url = "/api/runs/" + run_id
        run = record["trace"] = request("GET", trace_url)
        assert run["mode"] == "live"
        assert record["elapsed_ms"] < 120000
        if number == 8:
            assert run["outcome"] == expected["outcome"]
            assert job["report_id"] is None
            assert [(step["name"], step["outcome"], step["error_code"]) for step in run["steps"]] == [
                ("sprint", "retry", "jira_timeout"),
                ("sprint", "retry", "jira_timeout"),
                ("sprint", "failed", "jira_timeout"),
            ]
            with connect(cfg) as db:
                assert not db.execute("SELECT 1 FROM reports WHERE run_id=%s", (run_id,)).fetchone()
            return
        if number == 10:
            assert run["outcome"] == "failed" and run["steps"][-1]["name"] == "draft"
            assert run["steps"][-1]["outcome"] == "failed"
            assert run["steps"][-1]["usage"]["actual_output"] > 0
            with connect(cfg) as db:
                assert not db.execute("SELECT 1 FROM reports WHERE run_id=%s", (run_id,)).fetchone()
            return

        report = record["draft"] = request("GET", "/api/reports/" + job["report_id"], actor=author)
        path = "/api/reports/" + report["id"]
        evidence = report["evidence"]
        sections = report["sections"]
        assert report["complete"] == expected["complete"]
        assert run["steps"][-1]["usage"]["actual_output"] > 0
        assert all(item.get("project_id", project) == project for item in evidence.values())
        assert all(
            ref in evidence for items in sections.values() for item in items for ref in item["refs"]
        )
        assert report["state"] == "draft" and report["receipt"] is None

        def action(name, revision=1, expected=200, actor=None, **data):
            actor = actor or (author if name == "submit" else pm)
            return request(
                "POST",
                path + "/" + name,
                expected,
                actor,
                json={"expected_revision": revision, **data},
            )

        def edit(current):
            updated = {**current["sections"]}
            ref = next(key for key in evidence if key.startswith("jira:"))
            updated["actions"] = [
                {
                    "text": "Confirm readiness with the project team.",
                    "kind": "proposal",
                    "refs": [ref],
                }
            ]
            return request(
                "PATCH",
                path,
                actor=author,
                json={
                    "sections": updated,
                    "expected_revision": current["revision"],
                    "expected_state": current["state"],
                },
            )

        if "summary" in expected:
            assert sections["progress"][0]["text"] == expected["summary"]
        for key, fields in expected.get("issues", {}).items():
            for field, value in fields.items():
                assert evidence["jira:" + key][field] == value
        if number == 1:
            assert any(key.startswith("doc:") for key in evidence)
            assert {"sprint", "documents", "analysis", "draft"} <= {
                step["name"] for step in run["steps"] if step["outcome"] == "ok"
            }
            action("send", expected=409)
            action("submit", actor="alpha-member")
            action("approve")
            sent = action("send")
            assert sent["receipt"]["revision"] == 1 and sent["state"] == "sent"
        elif number == 2:
            assert len(sections["progress"][0]["refs"]) == expected["issue_count"]
        elif number == 5:
            assert not any(key.startswith("jira:") for key in evidence)
            assert not sections["blockers"] and sections["progress"][0]["text"].startswith(
                "No issues"
            )
        elif number == 6:
            request("POST", "/api/reports", 403, "beta-pm", json=body)
            request("GET", path, 404, "beta-pm")
            request("GET", trace_url, 404, "beta-pm")
            action("send", expected=404, actor="beta-pm")
            action("submit", actor="alpha-member")
            action("approve", expected=403, actor="alpha-member")
            action("reject", expected=403, actor="alpha-member", reason="Check access.")
            action("send", expected=409)
        elif number == 7:
            action("submit")
            request(
                "PATCH",
                path,
                409,
                author,
                json={"expected_revision": 1, "expected_state": "draft", "sections": sections},
            )
            rejected = action("reject", reason="Clarify readiness.")
            assert rejected["state"] == "rejected"
            assert edit(rejected)["revision"] == 2
            action("submit", 2)
            action("reject", 2, reason="Confirm the next action.")
            rejected = request("GET", path)
            assert edit(rejected)["revision"] == 3
            action("send", 2, 409)
            action("send", 3, 409)
            action("submit", 3)
            action("approve", 3)
            receipt = action("send", 3)["receipt"]
            assert receipt == action("send", 3)["receipt"]
        elif number == 9:
            assert run["outcome"] == "partial"
            action("submit", expected=409)
            action("send", expected=409)
            assert any(
                step["name"] == "documents" and step["outcome"] == "failed"
                for step in run["steps"]
            )
            assert any(key.startswith("jira:") for key in evidence)

        final = request("GET", path)
        record["review"] = {
            "state": final["state"],
            "revision": final["revision"],
            "history": final["history"],
            "receipt": final["receipt"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", type=int, choices=range(1, 11))
    args = parser.parse_args()
    cfg = replace(settings(), accounts=False)
    Provider(cfg, time.monotonic() + 1)
    args.output.mkdir(parents=True)
    results = []
    for case in CASES:
        number, project, sprint, title = (
            case[key] for key in ("case", "project", "sprint", "title")
        )
        if args.case and args.case != number:
            continue
        record = {
            "case": number,
            "title": title,
            "project": project,
            "sprint": sprint,
            "passed": True,
        }
        try:
            run_case(number, cfg, record)
        except (AssertionError, ValueError, KeyError, TypeError, httpx.HTTPError) as exc:
            record.update(
                passed=False,
                error=str(exc) if isinstance(exc, AssertionError) else type(exc).__name__,
            )
        (args.output / f"case-{number:02}.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf8"
        )
        print(number, "PASS" if record["passed"] else record.get("error"), flush=True)
        usage = next(
            (
                step.get("usage")
                for step in reversed(record.get("trace", {}).get("steps", []))
                if "usage" in step
            ),
            {},
        )
        results.append(
            {
                key: val
                for key, val in record.items()
                if key not in {"draft", "api", "trace", "review"}
            }
            | {"usage": usage}
        )
    fixture_paths = [
        ROOT.parent / "data/documents/manifest.json",
        CASE_FILE,
        ROOT.parent / "data/jira/issues.json",
    ]
    from ..documents.corpus import load_documents

    fixture_paths.extend(ROOT.parent / doc["source"] for doc in load_documents())
    summary = {
        "model": cfg.model,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "passed": sum(item["passed"] for item in results),
        "total": len(results),
        "cases": results,
        "fixture_hashes": {
            path.relative_to(ROOT.parent).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in fixture_paths
        },
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
