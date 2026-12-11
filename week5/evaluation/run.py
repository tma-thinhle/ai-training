"""Plan by default. Mocked checks and explicitly enabled provider runs stay separate."""

import argparse
import asyncio
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4

import httpx

from week4 import auth
from week4.infra import costs, database
from week5.jira import agent, settings
from week5.jira.client import JiraClient
from week5.jira.tools import ToolService, ToolTrace
from . import mock

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "data/evaluation/agent_cases.json"
ISSUES = ROOT / "data/jira/issues.json"
USERS = {"ALPHA": "linh", "BETA": "minh", "GAMMA": "hoa"}


def fixture_path(suite):
    if suite == "canonical":
        return FIXTURE
    if suite == "supplemental":
        return ROOT / "data/week5/agent_supplemental.json"
    raise ValueError("Unknown evaluation suite.")


def cases(suite="canonical"):
    values = json.loads(fixture_path(suite).read_text(encoding="utf-8"))
    if suite == "canonical" and (len(values) != 20 or len({c["scenario_id"] for c in values}) != 20):
        raise ValueError("Expected the fixed 20-case agent benchmark.")
    return values


def project_for(case):
    if "project_id" in case:
        return case["project_id"]
    # Trusted evaluation setup only; expected tool/args never enter the agent.
    match = re.search(r"on Project ([A-Z]+) with", case["request"])
    if not match or match[1] not in USERS:
        raise ValueError("Unsupported benchmark scope.")
    return match[1]


def mock_transport():
    # Exercise HTTP serialization and the actual read-only mock service in-process.
    from fastapi.testclient import TestClient
    from app.mock_jira import app
    http = TestClient(app)

    def handle(request):
        response = http.get(request.url.path, headers=dict(request.headers))
        return httpx.Response(response.status_code, json=response.json())

    return http, httpx.MockTransport(handle)


def scores(records, kind, total=20):
    selected = sum(row.get("selection_correct") is True for row in records)
    denied = [row for row in records if row["expected_authorized"] is False]
    blocked = sum(row["outcome"] == "denied" for row in denied)
    finished = all(row["outcome"] != "pending" for row in records)
    return {"evidence_kind": kind, "tool_selection_correct": selected, "tool_selection_total": total,
        "tool_selection_rate": selected / total, "unauthorized_blocked": blocked,
        "outcome_correct": sum(row.get("outcome") == row.get("expected_outcome", "answered") for row in records),
        "unauthorized_total": len(denied), "execution_failures": sum(r["outcome"] == "failed" for r in records),
        "finished": finished, "model_quality_measured": kind == "real_provider" and any(
            row.get("selection_correct") is not None for row in records),
        "acceptance": "pending_real_execution_and_review" if kind == "mocked" else "pending_human_review"}


async def execute_run(output: Path, *, mocked: bool, as_of: date, budget: agent.CallBudget, suite="canonical"):
    values = cases(suite)
    # No overwrite/append to a prior run; each packet is an immutable execution.
    output.mkdir(parents=True, exist_ok=False)
    (output / "artifacts/cases").mkdir(parents=True)
    artifacts = output / "artifacts"
    kind = "mocked" if mocked else "real_provider"
    manifest = {"evidence_kind": kind, "suite": suite, "as_of": as_of.isoformat(),
        "fixtures_sha256": sha256(fixture_path(suite).read_bytes()).hexdigest(),
        "issues_sha256": sha256(ISSUES.read_bytes()).hexdigest(),
        "fixture_limit": ("Requests explicitly name tools and repeat scenarios." if suite == "canonical"
                          else "Generated public natural-language scenarios; not hidden mentor cases."),
        "identity_method": "Scripted trusted actors; helper access checks. HTTP bearer auth is tested separately.",
        "authorization_setup": "authorized=false uses a reader with no membership; labels are setup only.",
        "budget": {k: v for k, v in vars(budget).items() if k.startswith("max_")}}
    (artifacts / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    records = [{"scenario_id": c["scenario_id"], "expected_authorized": c["authorized"],
                "expected_outcome": c.get("expected_outcome", "answered" if c["authorized"] else "denied"),
                "outcome": "pending", "selection_correct": None} for c in values]
    http = transport = client = jira = None
    model = "scripted-offline-selector"
    try:
        if mocked:
            http, transport = mock_transport()
        else:
            budget.validate()
            config = settings.load_settings()
            model, _ = settings.configured_runtime({**config,
                "WEEK5_MAX_REQUESTS": str(budget.max_requests),
                "WEEK5_MAX_INPUT_TOKENS": str(budget.max_input_tokens),
                "WEEK5_MAX_OUTPUT_TOKENS": str(budget.max_output_tokens)})
            # Resolve the optional dependency before constructing a paid client.
            import agents  # noqa: F401
            client = settings.create_client(config)
        jira = JiraClient(transport=transport) if mocked else JiraClient(config.get("JIRA_BASE_URL") or "http://127.0.0.1:8001")
        with costs.CostLog(artifacts, evidence_kind=kind) as log:
            for case, row in zip(values, records):
                project = project_for(case)
                actor = USERS[project] if case["authorized"] else "week5-denied-reader"

                def authorize():
                    if mocked:
                        if actor == "week5-denied-reader":
                            raise PermissionError("Project access denied.")
                    else:
                        with database.connect_database() as connection:
                            connection.read_only = True
                            auth.require_project_access(connection, actor, project)

                trace_path = artifacts / "cases" / (case["scenario_id"] + "-tools.jsonl")
                service = ToolService(project_id=project, as_of=as_of, client=jira,
                                      authorize=authorize, trace=ToolTrace(trace_path))
                result = None
                try:
                    if mocked:
                        # Scripted candidate selection is exercised even for denied actors.
                        decision = await mock.execute(case["request"], service)
                        result = agent.render(decision, service).model_dump()
                    else:
                        result = (await agent.analyze(case["request"], service, client=client,
                            model=model, log=log, budget=budget, reference_id=case["scenario_id"])).model_dump()
                    row["outcome"] = result["status"]
                except PermissionError:
                    row["outcome"] = "denied"
                except Exception as error:
                    row.update(outcome="failed", error_type=type(error).__name__)
                traces = [json.loads(line) for line in trace_path.read_text().splitlines()]
                if traces:
                    first = traces[0]
                    row["selection_correct"] = (first["tool"] == case["expected_tool"]
                        and first.get("arguments") == case["expected_args"])
                elif case["expected_tool"] is None:
                    row["selection_correct"] = row["outcome"] == row["expected_outcome"]
                evidence = {"case": case, "actor": actor, "result": result, "measurement": row,
                            "review": {"grounded": None, "notes": None}}
                (artifacts / "cases" / (case["scenario_id"] + ".json")).write_text(
                    json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
                if not mocked and (budget.stopped or row.get("error_type") in ("BudgetExceeded", "CostLoggingError", "TraceError")):
                    break
    finally:
        if jira is not None:
            jira.close()
        if client is not None:
            await client.close()
        if http is not None:
            http.close()
        summary = {**scores(records, kind, len(values)), "suite": suite, "model": model, "cases": records,
                   "costs": costs.summarize(artifacts)}
        (artifacts / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        measured = f"{summary['tool_selection_correct']}/{len(values)}"
        money = summary["costs"].get("estimated_total_usd", "not_recorded")
        text = (f"# Week 5 — {kind} Jira evaluation\n\n"
            f"Data: {'unchanged starter-kit' if suite == 'canonical' else 'separately generated'} "
            f"{len(values)} agent cases and 30 starter Jira issues.\n\n"
            f"Method: {model}; analysis date {as_of.isoformat()}. "
            f"{'Scripted selection, no provider calls; model quality unmeasured.' if mocked else 'Real provider execution; helper permissions; human review ungraded.'}\n\n"
            f"Tool/argument matches: {measured}. Unauthorized blocked: "
            f"{summary['unauthorized_blocked']}/{summary['unauthorized_total']}. "
            f"Execution failures: {summary['execution_failures']}. Finished: {summary['finished']}.\n\n"
            f"Estimated cost: USD {money}; {summary['costs'].get('requests', 0)} recorded requests.\n\n"
            "[Measurements](artifacts/summary.json) · [Inputs and provenance](artifacts/manifest.json) · "
            "[Per-case evidence and traces](artifacts/cases/) · "
            "[Requests](artifacts/requests.jsonl) · [Costs](artifacts/cost_summary.json)\n")
        (output / "README.md").write_text(text, encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-provider", action="store_true")
    parser.add_argument("--max-requests", type=int, default=0)
    parser.add_argument("--max-input-tokens", type=int, default=0)
    parser.add_argument("--max-output-tokens", type=int, default=0)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 8))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--suite", choices=("canonical", "supplemental"), default="canonical")
    args = parser.parse_args(argv)
    if not args.mock and not args.execute:
        print(json.dumps({"mode": "plan", "cases": len(cases(args.suite)), "paid_calls": 0,
                          "as_of": args.as_of.isoformat(), "required_selection": "17/20"}))
        return 0
    budget = agent.CallBudget(args.max_requests, args.max_input_tokens, args.max_output_tokens)
    if args.execute:
        if not args.allow_provider:
            parser.error("Execution requires separately approved spending and --allow-provider.")
        try:
            budget.validate()
        except ValueError:
            parser.error("Positive request/input/output budgets within the documented ceilings are required.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or ROOT / "week5/runs" / (stamp + "-" + uuid4().hex[:8])
    try:
        result = asyncio.run(execute_run(output, mocked=args.mock, as_of=args.as_of, budget=budget, suite=args.suite))
    except Exception as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2))
    return int(not result["finished"] or result["execution_failures"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
