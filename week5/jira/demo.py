"""Fixed, offline scenarios for the Jira demo menu."""

from typing import Literal

import httpx

from .agent import call_tool
from .models import AgentDecision
from .tools import RequestContext

DemoCase = Literal["cross-project", "write-refusal", "timeout"]


def timeout_transport(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("Simulated Jira timeout.", request=request)


async def execute(question: str, context: RequestContext, *, scenario: DemoCase, **kwargs) -> AgentDecision:
    if scenario == "write-refusal":
        return AgentDecision(status="refused", evidence_refs=[])

    project = context.project_id
    if scenario == "cross-project":
        project = "BETA" if project != "BETA" else "ALPHA"

    evidence = await call_tool(context, context.get_project_info, project_key=project)
    return AgentDecision(status="answered", evidence_refs=[evidence["evidence_ref"]])
