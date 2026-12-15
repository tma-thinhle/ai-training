"""Scripted offline selector, explicitly NOT a model-quality measurement."""

import ast
import re

from week5.jira.models import AgentDecision

WORKFLOW_ISSUE = re.compile(r"\b[A-Z][A-Z0-9_]*-[1-9][0-9]*\b", re.I)
ACTIVE_DEPENDENCY = re.compile(
    r"(?:waiting (?:on|for)|need [^.]+? from) (?:the [\w ]+? )?([A-Z][A-Z0-9_]*-[1-9][0-9]*)\b", re.I)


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
        return AgentDecision(status=status, evidence_refs=[], answer=None,
                             reason="unclear_request" if status == "needs_input" else None)
    evidence = service.invoke(*selected)
    return AgentDecision(status="answered", evidence_refs=[evidence["evidence_ref"]],
                         answer="Jira evidence is available for this request.", reason=None)


def workflow_route(request, service):
    """Fixed routing baseline. It can follow one explicit active dependency."""
    service.authorize()
    prompt = request.lower()
    if re.search(r"\b(mark|close|update|delete|write|send|secret)\b", prompt):
        return AgentDecision(status="refused", evidence_refs=[], answer=None, reason=None)

    issue = WORKFLOW_ISSUE.search(request)
    sprint = re.search(r"\bsprint\s+(\d+)\b", prompt)
    if issue:
        first = service.get_issue_details(issue[0].upper())
        row = first["data"]
        answer = (f"{row['issue_key']} is {row['status']}. Assignee: {row['assignee'] or 'unassigned'}. "
                  f"Blocker note: {row['blocker'] or 'none recorded'}.")
        refs = [first["evidence_ref"]]
        dependency = ACTIVE_DEPENDENCY.search(row["blocker"] or "")
        follow = re.search(r"\b(check|see|follow)\b.+\b(status|done|tickets|too)\b", prompt)
        dependency_key = dependency[1].upper() if dependency else None
        if row["blocked"] and dependency_key and follow and dependency_key.rsplit("-", 1)[0] == service.project_id:
            second = service.get_issue_details(dependency_key)
            refs.append(second["evidence_ref"])
            answer += f" {dependency_key} is {second['data']['status']}."
        return AgentDecision(status="answered", evidence_refs=refs, answer=answer, reason=None)

    if sprint and "project total" not in prompt:
        first = service.get_sprint_issues(service.project_id, int(sprint[1]))
        rows = first["data"]["issues"]
        blocked = re.search(r"\b(blocked|blockers?)\b", prompt)
        overdue = re.search(r"\b(late|overdue|past due)\b", prompt)
        matches = [row for row in rows if (not blocked or row["blocked"]) and (not overdue or row["overdue"])]
        label = "No sprint issues returned." if not rows else "No issues match the requested filters."
        answer = "\n".join(f"{row['issue_key']}: {row['status']}; blocker: {row['blocker'] or 'none recorded'}."
                           for row in matches) or label
        return AgentDecision(status="answered", evidence_refs=[first["evidence_ref"]], answer=answer, reason=None)

    if re.search(r"\b(how many|count|total)\b", prompt) and "project" in prompt:
        first = service.get_project_info(service.project_id)
        answer = f"{service.project_id} has {first['data']['issue_count']} Jira issues."
        return AgentDecision(status="answered", evidence_refs=[first["evidence_ref"]], answer=answer, reason=None)

    reason = "missing_sprint" if "sprint" in prompt else "missing_issue_key" if "ticket" in prompt else "unclear_request"
    return AgentDecision(status="needs_input", evidence_refs=[], answer=None, reason=reason)
