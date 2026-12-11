"""Jira routes extend the existing app and use its trusted authentication helpers."""

import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field, field_validator

from week4.infra import costs
from week4.ingestion.chunking import count_tokens
from week5.jira import agent as jira_agent, settings as jira_settings
from week5.jira.client import JiraClient, JiraNotFound, JiraUnavailable
from week5.jira.models import AnalysisResponse, ProjectKey
from week5.jira.tools import ToolService, ToolTrace

JIRA_RUNS_ROOT = Path(__file__).resolve().parent / "runs"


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


def create_router(*, authenticate: Callable, check_access: Callable, bearer) -> APIRouter:
    """Bind the current app's identity and membership checks without circular imports."""
    router = APIRouter(tags=["Jira analysis"])

    @router.post("/analyze-jira", response_model=AnalysisResponse)
    def analyze_jira(request: JiraRequest, user_id: str = Depends(authenticate),
                     credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AnalysisResponse:
        def authorize():
            if authenticate(credentials) != user_id:
                raise HTTPException(401, "Invalid or inactive token.", headers={"WWW-Authenticate": "Bearer"})
            check_access(user_id, request.project_id)

        try:
            # Deny access before reading provider settings or constructing clients.
            check_access(user_id, request.project_id)
            settings = jira_settings.load_settings()
            model, budget = jira_settings.configured_runtime(settings)
            as_of = date.fromisoformat(request.as_of) if request.as_of else datetime.now(timezone.utc).date()
            directory = JIRA_RUNS_ROOT / ("api-" + uuid4().hex)
            with costs.CostLog(directory) as log:
                trace = ToolTrace(directory / "tools.jsonl")

                async def execute():
                    client = jira_settings.create_client(settings)
                    try:
                        jira = JiraClient(settings.get("JIRA_BASE_URL") or "http://127.0.0.1:8001")
                        try:
                            service = ToolService(project_id=request.project_id, as_of=as_of,
                                                  client=jira, authorize=authorize, trace=trace)
                            result = await jira_agent.analyze(request.question, service, client=client,
                                model=model, log=log, budget=budget, reference_id=directory.name)
                            authorize()
                            return result
                        finally:
                            jira.close()
                    finally:
                        await client.close()

                return asyncio.run(execute())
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

    return router
