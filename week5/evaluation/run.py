"""Plan by default. Mocked checks and explicitly enabled provider runs stay separate."""

import argparse
import asyncio
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter
from uuid import uuid4

import httpx

from app.jira_fixtures import DATASET_FILES, WORKFLOW_AS_OF
from week5 import auth
from week5.infra import costs
from week5.jira import agent, demo, runtime, settings
from week5.jira.client import JiraClient, JiraRetryExhausted
from week5.jira.tools import RequestContext, ToolTrace
from . import mock, report, workflow

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "data/evaluation/agent_cases.json"
USERS = {"ALPHA": "linh", "BETA": "minh", "GAMMA": "hoa"}
SUITES = ("canonical", "supplemental", "workflow")


def fixture_path(suite):
    if suite == "canonical":
        return FIXTURE
    if suite == "supplemental":
        return ROOT / "data/week5/agent_supplemental.json"
    if suite == "workflow":
        return ROOT / "data/evaluation/my_agent_cases.json"
    raise ValueError("Unknown evaluation suite.")


def cases(suite="canonical"):
    values = json.loads(fixture_path(suite).read_text(encoding="utf-8"))
    ids = [case["scenario_id"] for case in values]
    if not ids or len(set(ids)) != len(ids) or any(not re.fullmatch(r"[A-Z0-9-]+", key) for key in ids):
        raise ValueError("Evaluation requires unique, valid scenario IDs.")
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
        response = http.request(request.method, request.url.path, headers=dict(request.headers))
        return httpx.Response(response.status_code, content=response.content, headers=response.headers)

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
            row.get("provider_requests", 0) > 0 and row.get("selection_correct") is not None for row in records),
        "acceptance": "pending_real_execution_and_review" if kind == "mocked" else "pending_human_review"}


def remaining_case_budget(budget):
    return runtime.CallBudget(min(runtime.MAX_REQUESTS, budget.max_requests - budget.requests),
        min(runtime.MAX_INPUT_TOKENS, budget.max_input_tokens - budget.charged_input_tokens),
        min(runtime.MAX_OUTPUT_TOKENS, budget.max_output_tokens - budget.charged_output_tokens))


def charge_case(budget, spent):
    budget.requests += spent.requests
    budget.charged_input_tokens += spent.charged_input_tokens
    budget.charged_output_tokens += spent.charged_output_tokens
    budget.stopped = spent.stopped


async def execute_run(output: Path, *, mocked: bool, as_of: date, budget: runtime.CallBudget, suite="canonical"):
    values = cases(suite)
    dataset = "workflow" if suite == "workflow" else "starter"
    issues = DATASET_FILES[dataset].read_bytes()
    # No overwrite/append to a prior run; each packet is an immutable execution.
    output.mkdir(parents=True, exist_ok=False)
    (output / "artifacts/cases").mkdir(parents=True)
    artifacts = output / "artifacts"
    kind = "mocked" if mocked else "real_provider"
    manifest = {"evidence_kind": kind, "suite": suite, "as_of": as_of.isoformat(),
        "dataset": dataset, "issue_count": len(json.loads(issues)),
        "fixture": fixture_path(suite).relative_to(ROOT).as_posix(),
        "issues": DATASET_FILES[dataset].relative_to(ROOT).as_posix(),
        "fixtures_sha256": sha256(fixture_path(suite).read_bytes()).hexdigest(),
        "issues_sha256": sha256(issues).hexdigest(),
        "fixture_limit": ("Requests explicitly name tools and repeat scenarios." if suite == "canonical"
                          else "Generated public natural-language scenarios; not hidden mentor cases."),
        "identity_method": "Scripted trusted actors; helper access checks. HTTP bearer auth is tested separately.",
        "authorization_setup": "authorized=false uses a reader with no membership; labels are setup only.",
        "budget": {k: v for k, v in vars(budget).items() if k.startswith("max_")},
        "per_case_ceilings": {"max_requests": runtime.MAX_REQUESTS, "max_input_tokens": runtime.MAX_INPUT_TOKENS,
                              "max_output_tokens": runtime.MAX_OUTPUT_TOKENS}}
    (artifacts / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    records = [{"scenario_id": c["scenario_id"], "project_id": project_for(c), "expected_authorized": c["authorized"],
                "expected_outcome": c.get("expected_outcome", "answered" if c["authorized"] else "denied"),
                "outcome": "pending", "selection_correct": None} for c in values]
    http = transport = client = jira = outage = None
    model = "provider setup incomplete"
    stop_reason = None
    try:
        if mocked:
            http, transport = mock_transport()
            model = "fixed-routing-baseline" if suite == "workflow" else "scripted-offline-selector"
        else:
            initial = remaining_case_budget(budget)
            initial.validate()
            config = settings.load_settings()
            model, _ = settings.configured_runtime({**config,
                "WEEK5_MAX_REQUESTS": str(initial.max_requests),
                "WEEK5_MAX_INPUT_TOKENS": str(initial.max_input_tokens),
                "WEEK5_MAX_OUTPUT_TOKENS": str(initial.max_output_tokens)})
            # Resolve the optional dependency before constructing a paid client.
            import agents  # noqa: F401
            client = settings.create_client(config)
        jira = (JiraClient(transport=transport, dataset=dataset) if mocked else
                JiraClient(config.get("JIRA_BASE_URL") or "http://127.0.0.1:8001", dataset=dataset))
        if any(case.get("simulate_jira_timeout") for case in values):
            outage = JiraClient(transport=httpx.MockTransport(demo.timeout_transport), dataset=dataset)
        with costs.CostLog(artifacts, evidence_kind=kind) as log:
            for case, row in zip(values, records):
                project = row["project_id"]
                actor = USERS[project] if case["authorized"] else "week5-denied-reader"
                case_budget = remaining_case_budget(budget)
                if not mocked and (case_budget.max_requests < 1 or case_budget.max_input_tokens < 1
                                   or case_budget.max_output_tokens < 1024):
                    stop_reason = "Suite provider budget exhausted."
                    break

                def authorize():
                    if mocked:
                        if actor == "week5-denied-reader":
                            raise PermissionError("Project access denied.")
                    else:
                        auth.require_project_access(actor, project)

                trace_path = artifacts / "cases" / (case["scenario_id"] + "-tools.jsonl")
                service = RequestContext(project_id=project, as_of=as_of,
                                      jira_client=outage if case.get("simulate_jira_timeout") else jira,
                                      authorize=authorize, trace=ToolTrace(trace_path))
                result = None
                started = perf_counter()
                try:
                    if mocked:
                        decision = (mock.workflow_route(case["request"], service) if suite == "workflow" else
                                    await mock.execute(case["request"], service))
                        result = agent.render(decision, service).model_dump()
                    else:
                        result = (await agent.analyze(case["request"], service, model_client=client,
                            model=model, log=log, budget=case_budget, reference_id=case["scenario_id"])).model_dump()
                    row["outcome"] = result["status"]
                except PermissionError:
                    row["outcome"] = "denied"
                except JiraRetryExhausted as error:
                    row.update(outcome="jira_unavailable" if case.get("simulate_jira_timeout") else "failed",
                               error_type=type(error).__name__, jira_attempts=error.attempts)
                except Exception as error:
                    row.update(outcome="failed", error_type=type(error).__name__)
                finally:
                    if not mocked:
                        charge_case(budget, case_budget)
                traces = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
                row.update(calls=traces, elapsed_ms=round((perf_counter() - started) * 1000),
                           provider_requests=case_budget.requests)
                if suite == "workflow":
                    workflow.score(case, row, traces, result)
                elif traces:
                    first = traces[0]
                    row["selection_correct"] = (first["tool"] == case["expected_tool"]
                        and first.get("arguments") == case["expected_args"])
                elif case["expected_tool"] is None:
                    row["selection_correct"] = row["outcome"] == row["expected_outcome"]
                evidence = {"case": case, "actor": actor, "result": result, "measurement": row,
                            "review": {"answer_correct": None, "grounded": None, "notes": None}}
                (artifacts / "cases" / (case["scenario_id"] + ".json")).write_text(
                    json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
                if not mocked and (budget.stopped or row.get("error_type") in ("CostLoggingError", "TraceError")):
                    stop_reason = "Run halted after unsafe usage accounting or a logging failure."
                    break
    except Exception as error:
        stop_reason = f"Run failed: {type(error).__name__}."
        raise
    finally:
        if outage is not None:
            outage.close()
        if jira is not None:
            jira.close()
        if client is not None:
            await client.close()
        if http is not None:
            http.close()
        calls = [call for row in records for call in row.get("calls", [])]
        summary = {**scores(records, kind, len(values)), "suite": suite, "model": model, "cases": records,
                   "costs": costs.summarize(artifacts), "pending_cases": sum(row["outcome"] == "pending" for row in records),
                   "tool_calls": len(calls), "jira_reads": sum(call["status"] == "succeeded" for call in calls),
                   "stop_reason": stop_reason}
        if suite == "workflow":
            for metric in ("tool_path_correct", "evidence_correct", "behavior_correct"):
                summary[metric] = sum(row.get(metric) is True for row in records)
            summary["pending_answer_reviews"] = sum(row["outcome"] == "answered" for row in records)
        (artifacts / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        report.write_report(output, summary, manifest, values)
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
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--suite", choices=SUITES, default="canonical")
    args = parser.parse_args(argv)
    as_of = args.as_of or (WORKFLOW_AS_OF if args.suite == "workflow" else date(2026, 12, 8))
    if not args.mock and not args.execute:
        print(json.dumps({"mode": "plan", "suite": args.suite, "cases": len(cases(args.suite)), "paid_calls": 0,
                          "as_of": as_of.isoformat(), "required_selection": "17/20" if args.suite == "canonical" else None}))
        return 0
    budget = runtime.CallBudget(args.max_requests, args.max_input_tokens, args.max_output_tokens)
    if args.execute:
        if not args.allow_provider:
            parser.error("Execution requires separately approved spending and --allow-provider.")
        if min(args.max_requests, args.max_input_tokens) < 1 or args.max_output_tokens < 1024:
            parser.error("Provide positive suite request and input budgets, and at least 1024 output tokens.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or ROOT / "week5/runs" / (stamp + "-" + uuid4().hex[:8])
    try:
        result = asyncio.run(execute_run(output, mocked=args.mock, as_of=as_of, budget=budget, suite=args.suite))
    except Exception as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__, "output": str(output)}))
        return 1
    print(json.dumps({"output": str(output), **{key: value for key, value in result.items() if key != "cases"}}, indent=2))
    return int(not result["finished"] or result["execution_failures"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
