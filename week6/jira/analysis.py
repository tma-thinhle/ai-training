import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

KEY = r"\b[A-Z][A-Z0-9_]*-[1-9]\d*\b"


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    issue_key: str = Field(pattern="^" + KEY + "$")
    project_id: str
    sprint_id: int = Field(gt=0)
    status: Literal["Done", "Blocked", "In Progress", "In Review", "To Do"]
    summary: str = Field(min_length=1, max_length=500)
    blocker: str | None = Field(max_length=800)
    assignee: str | None = Field(max_length=100)
    due_date: str | None
    priority: str
    issue_type: str

    @field_validator("due_date")
    @classmethod
    def check_date(cls, value):
        if value:
            date.fromisoformat(value)
        return value

    def finding(self, as_of: date) -> dict:
        active = self.status != "Done"
        return {
            **self.model_dump(),
            "blocked": active and (self.status == "Blocked" or bool((self.blocker or "").strip())),
            "overdue": active and bool(self.due_date) and date.fromisoformat(self.due_date) < as_of,
        }


def dependencies(issues: list[dict], project: str, fetch, as_of: date):
    seen = {issue["issue_key"] for issue in issues}
    queue = [(issue, 0) for issue in issues]
    linked = []
    gaps = []
    for issue, depth in queue:
        if not issue["blocked"]:
            continue
        for key in re.findall(KEY, issue["blocker"] or ""):
            if key in seen or not key.startswith(project + "-"):
                continue
            if depth >= 2 or len(seen) - len(issues) >= 5:
                gaps.append("Dependency lookup limit reached.")
                continue
            seen.add(key)
            try:
                detail = fetch(key).finding(as_of)
            except ConnectionError:
                gaps.append("A dependency could not be verified.")
                continue
            linked.append(detail)
            queue.append((detail, depth + 1))
    return linked, gaps
