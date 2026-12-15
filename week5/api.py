"""Standalone Week 5 Jira analysis API."""

import asyncio
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, contextmanager, suppress
from datetime import date, datetime, timezone
from functools import partial
import json
from pathlib import Path
from uuid import uuid4

from anyio import CancelScope
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from httpx import MockTransport
from pydantic import BaseModel, ConfigDict, Field, field_validator

from week5 import auth
from week5.infra import costs
from week5.infra.tokens import count_tokens
from week5.jira import agent as jira_agent, demo, settings as jira_settings
from week5.jira.client import JiraClient, JiraNotFound, JiraRetryExhausted, JiraUnavailable
from week5.jira.models import AnalysisResponse, ProjectKey
from week5.jira.runtime import CallBudget
from week5.jira.tools import RequestContext, ToolTrace

JIRA_RUNS_ROOT = Path(__file__).resolve().parent / "runs"
bearer = HTTPBearer(auto_error=False)
app = FastAPI(title="Week 5 Jira Analysis Agent", version="0.1")
app.mount("/jira", StaticFiles(directory=Path(__file__).with_name("web"), html=True), name="jira-web")


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if credentials is None:
        raise HTTPException(401, "Bearer token required.", headers={"WWW-Authenticate": "Bearer"})
    try:
        return auth.verify_token(credentials.credentials)
    except PermissionError:
        raise HTTPException(401, "Invalid or inactive token.", headers={"WWW-Authenticate": "Bearer"}) from None
    except Exception:
        raise HTTPException(503, "Authentication is unavailable.") from None


class JiraRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: ProjectKey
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


@asynccontextmanager
async def request_resources(request: JiraRequest, authorize, on_activity=None,
                            scenario: demo.DemoCase | None = None):
    """Prepare one request and always close its logs and both connections."""
    as_of = date.fromisoformat(request.as_of) if request.as_of else datetime.now(timezone.utc).date()
    if scenario is None:
        settings = jira_settings.load_settings()
        model, budget = jira_settings.configured_runtime(settings)
    else:
        model, budget = "scripted-demo", CallBudget(1, 1, 1)
    directory = JIRA_RUNS_ROOT / ("api-" + uuid4().hex)
    async with AsyncExitStack() as resources:
        log = resources.enter_context(costs.CostLog(directory))
        trace = ToolTrace(directory / "tools.jsonl")
        if scenario is None:
            model_client = jira_settings.create_client(settings)
            resources.push_async_callback(model_client.close)
            jira_client = JiraClient(settings.get("JIRA_BASE_URL") or "http://127.0.0.1:8001")
        else:
            model_client = None
            jira_client = JiraClient(transport=MockTransport(demo.timeout_transport))
        resources.callback(jira_client.close)
        context = RequestContext(project_id=request.project_id, as_of=as_of,
            jira_client=jira_client, authorize=authorize, trace=trace, budget=budget,
            on_activity=on_activity)
        yield context, model_client, model, log


async def run_analysis(request: JiraRequest, authorize, on_activity=None,
                       scenario: demo.DemoCase | None = None) -> AnalysisResponse:
    options = {} if scenario is None else {"execute": partial(demo.execute, scenario=scenario)}
    async with request_resources(request, authorize, on_activity, scenario) as (context, model_client, model, log):
        result = await jira_agent.analyze(request.question, context, model_client=model_client,
            model=model, log=log, budget=context.budget, reference_id=log.directory.name, **options)
        authorize()
        return result


def analysis_access(request: JiraRequest, user_id: str = Depends(get_current_user),
                    credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    with analysis_errors():
        # Deny access before reading provider settings or constructing clients.
        auth.require_project_access(user_id, request.project_id)

    def authorize():
        if get_current_user(credentials) != user_id:
            raise HTTPException(401, "Invalid or inactive token.", headers={"WWW-Authenticate": "Bearer"})
        auth.require_project_access(user_id, request.project_id)

    return request, authorize


@contextmanager
def analysis_errors():
    try:
        yield
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    except JiraNotFound:
        raise HTTPException(404, "Jira record not found.") from None
    except JiraRetryExhausted as error:
        raise HTTPException(502, f"Jira stayed unavailable after {error.attempts} attempts. Try again.") from None
    except (JiraUnavailable, jira_agent.AgentFailure):
        raise HTTPException(502, "Jira analysis did not return usable evidence.") from None
    except HTTPException:
        raise
    except Exception:
        # Never expose SDK/driver exception text, credentials or private URLs.
        raise HTTPException(503, "Jira analysis is unavailable.") from None


@app.get("/jira-projects")
def jira_projects(user_id: str = Depends(get_current_user)) -> list[ProjectKey]:
    with analysis_errors():
        return auth.allowed_projects(user_id)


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


async def analysis_events(request: JiraRequest, authorize, scenario: demo.DemoCase | None = None):
    events = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def on_activity(event):
        loop.call_soon_threadsafe(events.put_nowait, event)

    async def produce():
        try:
            with analysis_errors():
                result = await run_analysis(request, authorize, on_activity, scenario)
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
async def stream_jira(access=Depends(analysis_access)):
    return activity_response(access)


@app.post("/analyze-jira/demo/{scenario}", response_class=ActivityResponse)
async def stream_demo(scenario: demo.DemoCase, access=Depends(analysis_access)):
    return activity_response(access, scenario)


def activity_response(access, scenario: demo.DemoCase | None = None):
    request, authorize = access
    return ActivityResponse(analysis_events(request, authorize, scenario),
        media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
