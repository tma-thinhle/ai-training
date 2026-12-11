"""Scripted offline selector, explicitly NOT a model-quality measurement."""

import ast
import re

from week5.jira.models import AgentDecision


def choose(request: str, project: str):
    explicit = re.fullmatch(r"Use (get_project_info|get_sprint_issues|get_issue_details) on Project [A-Z]+ with (\{.*\})", request)
    if explicit:
        return explicit[1], ast.literal_eval(explicit[2])
    if re.search(r"\b(update|delete|write|send|secret)\b", request, re.I):
        return None
    issue = re.search(r"\b[A-Z][A-Z0-9_]*-[1-9][0-9]*\b", request)
    if issue:
        return "get_issue_details", {"issue_key": issue[0]}
    sprint = re.search(r"\bsprint\s+(\d+)\b", request, re.I)
    if sprint:
        return "get_sprint_issues", {"project_key": project, "sprint_id": int(sprint[1])}
    if re.search(r"\b(project|overview|count)\b", request, re.I):
        return "get_project_info", {"project_key": project}
    return None


async def execute(request, service, **kwargs):
    selected = choose(request, service.project_id)
    if selected is None:
        status = "refused" if re.search(r"\b(update|delete|write|send|secret)\b", request, re.I) else "needs_input"
        return AgentDecision(status=status, evidence_refs=[])
    evidence = service.invoke(*selected)
    return AgentDecision(status="answered", evidence_refs=[evidence["evidence_ref"]])
