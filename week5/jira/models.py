"""Strict wire data and deterministic evidence; no provider or database work."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProjectKey = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}$")]
IssueKey = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]{0,8}$")]
SprintId = Annotated[int, Field(gt=0, le=100000)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ProjectArgs(StrictModel):
    project_key: ProjectKey


class SprintArgs(ProjectArgs):
    sprint_id: SprintId


class IssueArgs(StrictModel):
    issue_key: IssueKey


class ProjectInfo(ProjectArgs):
    issue_count: int = Field(ge=0, le=10000)


class IssueSummary(StrictModel):
    issue_key: IssueKey
    project_id: ProjectKey
    sprint_id: SprintId
    status: Literal["To Do", "In Progress", "In Review", "Blocked", "Done"]
    summary: str = Field(min_length=1, max_length=2000)
    due_date: str | None
    blocker: str | None = Field(max_length=2000)
    priority: str = Field(min_length=1, max_length=20)

    @field_validator("due_date")
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() != value:
                raise ValueError("Expected an ISO calendar date.")
        return value


class Issue(IssueSummary):
    assignee: str | None = Field(max_length=200)
    issue_type: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=4000)
    dependency_keys: list[IssueKey] = Field(default_factory=list, max_length=10)


class SprintPage(StrictModel):
    total: int = Field(ge=0, le=10000)
    issues: list[IssueSummary]


class AgentDecision(StrictModel):
    status: Literal["answered", "refused", "needs_input"]
    evidence_refs: list[str] = Field(max_length=12)
    answer: str | None
    reason: Literal["missing_sprint", "missing_issue_key", "unclear_request"] | None


class AnalysisResponse(StrictModel):
    project_id: ProjectKey
    as_of: str
    status: Literal["answered", "refused", "needs_input"]
    answer: str
    decision: AgentDecision
    evidence: list[dict]
    export: dict | None = None
