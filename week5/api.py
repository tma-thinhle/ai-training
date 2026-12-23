"""Standalone Week 5 Jira analysis API."""

import asyncio
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, contextmanager, suppress
from datetime import date, datetime, timezone
from functools import partial
import json
from pathlib import Path
import re
from typing import Literal
from uuid import uuid4

from anyio import CancelScope
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from httpx import MockTransport
from openai import APIConnectionError
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.jira_fixtures import DatasetKey, WORKFLOW_AS_OF
from app.mock_jira import PROJECTS
from week5.infra import costs
from week5.infra.tokens import count_tokens
from week5.jira import agent as jira_agent, demo, settings as jira_settings
from week5.jira.client import JiraClient, JiraNotFound, JiraRateLimited, JiraRetryExhausted, JiraUnavailable
from week5.jira.models import AnalysisResponse, ProjectKey, SprintId, StrictModel
from week5.jira.tools import RequestContext, ToolTrace

JIRA_RUNS_ROOT = Path(__file__).resolve().parent / "runs"
app = FastAPI(title="Week 5 Jira Analysis Agent", version="0.1")
app.mount("/jira", StaticFiles(directory=Path(__file__).with_name("web"), html=True), name="jira-web")


class JiraRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: ProjectKey
    dataset: DatasetKey = "starter"
    authorized: bool = False
    question: str = Field(min_length=1, max_length=8000)
    as_of: str | None = None

    @field_validator("question")
    @classmethod
    def valid_question(cls, value):
        if not value.strip() or count_tokens(value) > 512:
            raise ValueError("Question must contain text and fit 512 tokens.")
        return value

    @field_validator("as_of")
    @classmethod
    def valid_date(cls, value):
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected an ISO calendar date.")
        return value


class JiraStreamRequest(JiraRequest):
    simulate_jira_timeout: bool = False
    demo_scenario: Literal["retry", "partial", "rate-limit"] | None = None


class CsvRequest(StrictModel):
    project_id: ProjectKey
    sprint_id: SprintId
    dataset: DatasetKey
    authorized: bool
    row_count: int = Field(ge=0, le=10000)


@asynccontextmanager
async def request_resources(request: JiraRequest, authorize, on_activity=None,
                            simulate_timeout: bool = False):
    """Prepare one request and always close its logs and both connections."""
    as_of = date.fromisoformat(request.as_of) if request.as_of else (
        WORKFLOW_AS_OF if request.dataset == "workflow" else datetime.now(timezone.utc).date())
    settings = jira_settings.load_settings()
    model, budget = jira_settings.configured_runtime(settings)
    directory = JIRA_RUNS_ROOT / ("api-" + uuid4().hex)
    async with AsyncExitStack() as resources:
        log = resources.enter_context(costs.CostLog(directory))
        trace = ToolTrace(directory / "tools.jsonl")
        (directory / "trace_request.json").write_text(json.dumps({
            "at_utc": datetime.now(timezone.utc).isoformat(), "project_id": request.project_id,
            "dataset": request.dataset, "question": request.question, "model": model,
        }, ensure_ascii=False), encoding="utf-8")
        model_client = jira_settings.create_client(settings)
        resources.push_async_callback(model_client.close)
        scenario = getattr(request, "demo_scenario", None)
        retry_callback = partial(demo.report_retry, on_activity) if on_activity else None
        if simulate_timeout:
            jira_client = JiraClient(transport=MockTransport(demo.timeout_transport),
                on_retry=retry_callback, dataset=request.dataset)
        else:
            jira_client = JiraClient(settings.get("JIRA_BASE_URL") or "http://127.0.0.1:8001",
                                     **({"transport": demo.DemoTransport(scenario)} if scenario else {}),
                                     on_retry=retry_callback, dataset=request.dataset)
        resources.callback(jira_client.close)
        demo_first_tool = {"partial": "check_sprint_dependencies", "rate-limit": "get_project_info"}.get(scenario)
        context = RequestContext(project_id=request.project_id, as_of=as_of,
            jira_client=jira_client, authorize=authorize, trace=trace, budget=budget,
            on_activity=on_activity, first_tool=demo_first_tool)
        yield context, model_client, model, log


async def run_analysis(request: JiraRequest, authorize, on_activity=None,
                       simulate_timeout: bool = False) -> AnalysisResponse:
    async with request_resources(request, authorize, on_activity, simulate_timeout) as (context, model_client, model, log):
        result = await jira_agent.analyze(request.question, context, model_client=model_client,
            model=model, log=log, budget=context.budget, reference_id=log.directory.name)
        authorize()
        return result


def require_access(project_id: str, authorized: bool):
    if not authorized:
        raise HTTPException(403, "Authorization is off. Turn on Authorize to use Jira.")
    if project_id not in PROJECTS:
        raise HTTPException(403, "Project access denied.")


def analysis_access(request: JiraRequest):
    authorize = partial(require_access, request.project_id, request.authorized)
    authorize()
    return request, authorize


def stream_access(request: JiraStreamRequest):
    return analysis_access(request)


@contextmanager
def analysis_errors():
    try:
        yield
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    except JiraNotFound:
        raise HTTPException(404, "Jira record not found.") from None
    except JiraRateLimited as error:
        if error.retry_after is not None:
            raise HTTPException(429, f"Jira rate limit reached. Try again in {error.retry_after} seconds.",
                                headers={"Retry-After": str(error.retry_after)}) from None
        raise HTTPException(429, "Jira rate limit reached. Try again shortly.") from None
    except JiraRetryExhausted as error:
        raise HTTPException(502, f"Jira stayed unavailable after {error.attempts} attempts. Try again.") from None
    except (JiraUnavailable, jira_agent.AgentFailure):
        raise HTTPException(502, "Jira analysis did not return usable evidence.") from None
    except APIConnectionError:
        raise HTTPException(503, "Could not connect to the model provider. Try again.") from None
    except HTTPException:
        raise
    except Exception:
        # Never expose SDK/driver exception text, credentials or private URLs.
        raise HTTPException(503, "Jira analysis is unavailable.") from None


@app.get("/jira-projects")
def jira_projects() -> list[ProjectKey]:
    return sorted(PROJECTS)


def read_trace_json(directory: Path, filename: str) -> dict:
    path = directory / filename
    try:
        if path.resolve(strict=True) == path:
            with path.open(encoding="utf-8") as file:
                record = json.loads(file.read(32_000))
                if isinstance(record, dict):
                    return record
    except (OSError, ValueError):
        pass
    return {}


@app.get("/jira-traces")
def jira_traces(project_id: ProjectKey, response: Response, authorized: bool = False):
    require_access(project_id, authorized)
    response.headers["Cache-Control"] = "no-store"
    root = JIRA_RUNS_ROOT.resolve()
    traces = []
    for directory in root.glob("api-*"):
        if not re.fullmatch(r"api-[0-9a-f]{32}", directory.name):
            continue
        path = directory / "tools.jsonl"
        try:
            if path.resolve(strict=True) == path:
                traces.append((path.stat().st_mtime, path))
        except OSError:
            continue

    runs = []
    for _, path in sorted(traces, reverse=True)[:200]:
        metadata = read_trace_json(path.parent, "trace_request.json")
        if metadata and metadata.get("project_id") != project_id:
            continue
        rows = []
        try:
            with path.open(encoding="utf-8") as file:
                for line in file.read(128_000).splitlines():
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(row, dict) or row.get("status") == "denied":
                        continue
                    arguments = row.get("arguments", {})
                    if not isinstance(arguments, dict):
                        continue
                    key = arguments.get("issue_key")
                    scope = arguments.get("project_key") or (key.rsplit("-", 1)[0] if isinstance(key, str) else None)
                    if scope == project_id:
                        rows.append(row)
        except (OSError, UnicodeError):
            continue
        if metadata or rows:
            summary = read_trace_json(path.parent, "cost_summary.json")
            cost_fields = ("estimated_total_usd", "known_subtotal_usd", "requests", "unknown_cost_requests")
            cost = {field: summary.get(field) for field in cost_fields} if "requests" in summary else None
            runs.append({"run_id": path.parent.name,
                         "at_utc": metadata.get("at_utc") or (rows[0].get("at_utc") if rows else None),
                         "question": metadata.get("question"), "dataset": metadata.get("dataset"),
                         "model": metadata.get("model"), "cost": cost, "events": rows})
            if len(runs) == 30:
                break
    return {"runs": runs}


@app.post("/jira-export")
def download_jira_csv(request: CsvRequest):
    require_access(request.project_id, request.authorized)
    with analysis_errors():
        settings = jira_settings.load_settings()
        client = JiraClient(settings.get("JIRA_BASE_URL") or "http://127.0.0.1:8001", dataset=request.dataset)
        try:
            csv = client.export_sprint_csv(request.project_id, request.sprint_id, request.row_count)
        finally:
            client.close()
        filename = f"{request.project_id}-sprint-{request.sprint_id}.csv"
        return Response(csv, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                                             "Cache-Control": "no-store"})


@app.post("/analyze-jira", response_model=AnalysisResponse)
def analyze_jira(access=Depends(analysis_access)) -> AnalysisResponse:
    request, authorize = access
    with analysis_errors():
        return asyncio.run(run_analysis(request, authorize))


class ActivityResponse(StreamingResponse):
    async def stream_response(self, send):
        # Close the generator even if a disconnect interrupts an outbound send.
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


async def analysis_events(request: JiraRequest, authorize, simulate_timeout: bool = False):
    events = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def on_activity(event):
        loop.call_soon_threadsafe(events.put_nowait, event)

    async def produce():
        try:
            with analysis_errors():
                result = await run_analysis(request, authorize, on_activity, simulate_timeout)
        except HTTPException as error:
            event = {"type": "error", "status": error.status_code, "message": error.detail}
        else:
            event = {"type": "result", "analysis": result.model_dump()}
        loop.call_soon(events.put_nowait, event)

    task = asyncio.create_task(produce())
    try:
        while True:
            try:
                event = await asyncio.wait_for(events.get(), timeout=10)
            except TimeoutError:
                yield "\n"
                continue
            yield json.dumps(event) + "\n"
            if event["type"] in {"result", "error"}:
                break
    finally:
        task.cancel()
        with CancelScope(shield=True), suppress(asyncio.CancelledError):
            await task


@app.post("/analyze-jira/stream", response_class=ActivityResponse)
async def stream_jira(access=Depends(stream_access)):
    request, authorize = access
    return ActivityResponse(analysis_events(request, authorize, request.simulate_jira_timeout),
        media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
