"""Compute flags in Python; preserve the upstream issue fields verbatim."""

from datetime import date

from .models import IssueSummary


def issue_finding(issue: IssueSummary, as_of: date) -> dict:
    unfinished = issue.status != "Done"
    overdue = unfinished and issue.due_date is not None and date.fromisoformat(issue.due_date) < as_of
    blocked = unfinished and (issue.status == "Blocked" or bool(issue.blocker and issue.blocker.strip()))
    return {**issue.model_dump(exclude_unset=True), "overdue": overdue, "blocked": blocked}


def sprint_health(issues: list[IssueSummary], as_of: date) -> dict:
    findings = [issue_finding(issue, as_of) for issue in issues]
    overdue = [item["issue_key"] for item in findings if item["overdue"]]
    blocked = [item["issue_key"] for item in findings if item["blocked"]]
    return {"as_of": as_of.isoformat(), "issues": findings, "overdue_issue_keys": overdue,
            "blocked_issue_keys": blocked, "summary": f"{len(overdue)} overdue; {len(blocked)} blocked."}
