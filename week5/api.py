"""Standalone Week 5 Jira analysis API."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator

from week5 import auth
from week5.infra import costs
from week5.infra.tokens import count_tokens
from week5.jira import agent as jira_agent, settings as jira_settings
from week5.jira.client import JiraClient, JiraNotFound, JiraUnavailable
from week5.jira.models import AnalysisResponse, ProjectKey
from week5.jira.tools import RequestContext, ToolTrace

JIRA_RUNS_ROOT = Path(__file__).resolve().parent / "runs"
bearer = HTTPBearer(auto_error=False)
app = FastAPI(title="Week 5 Jira Analysis Agent", version="0.1")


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
async def request_resources(request: JiraRequest, authorize):
    """Prepare one request and always close its logs and both connections."""
    settings = jira_settings.load_settings()
    model, budget = jira_settings.configured_runtime(settings)
    as_of = date.fromisoformat(request.as_of) if request.as_of else datetime.now(timezone.utc).date()
    directory = JIRA_RUNS_ROOT / ("api-" + uuid4().hex)
    async with AsyncExitStack() as resources:
        log = resources.enter_context(costs.CostLog(directory))
        trace = ToolTrace(directory / "tools.jsonl")
        model_client = jira_settings.create_client(settings)
        resources.push_async_callback(model_client.close)
        jira_client = JiraClient(settings.get("JIRA_BASE_URL") or "http://127.0.0.1:8001")
        resources.callback(jira_client.close)
        context = RequestContext(project_id=request.project_id, as_of=as_of,
            jira_client=jira_client, authorize=authorize, trace=trace, budget=budget)
        yield context, model_client, model, log


async def run_analysis(request: JiraRequest, authorize) -> AnalysisResponse:
    async with request_resources(request, authorize) as (context, model_client, model, log):
        result = await jira_agent.analyze(request.question, context, model_client=model_client,
            model=model, log=log, budget=context.budget, reference_id=log.directory.name)
        authorize()
        return result


@app.post("/analyze-jira", response_model=AnalysisResponse)
def analyze_jira(request: JiraRequest, user_id: str = Depends(get_current_user),
                 credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AnalysisResponse:
    def authorize():
        if get_current_user(credentials) != user_id:
            raise HTTPException(401, "Invalid or inactive token.", headers={"WWW-Authenticate": "Bearer"})
        auth.require_project_access(user_id, request.project_id)

    try:
        # Deny access before reading provider settings or constructing clients.
        auth.require_project_access(user_id, request.project_id)
        return asyncio.run(run_analysis(request, authorize))
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    except JiraNotFound:
        raise HTTPException(404, "Jira record not found.") from None
    except (JiraUnavailable, jira_agent.AgentFailure):
        raise HTTPException(502, "Jira analysis did not return usable evidence.") from None
    except HTTPException:
        raise
    except Exception:
        # Never expose SDK/driver exception text, credentials or private URLs.
        raise HTTPException(503, "Jira analysis is unavailable.") from None
