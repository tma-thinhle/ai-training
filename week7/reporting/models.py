from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..jira.analysis import Issue

SNAPSHOT_DATE = date(2026, 12, 15)
DemoScenario = Literal["jira-retry", "jira-unavailable", "retrieval-partial"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Generate(Model):
    project_id: str = Field(pattern=r"^[A-Z]{1,20}$")
    sprint_id: int = Field(strict=True, gt=0, le=100000)
    as_of: date = Field(default_factory=date.today)
    demo_scenario: DemoScenario | None = None


class Item(Model):
    text: str = Field(min_length=1, max_length=2000)
    kind: Literal["fact", "inference", "proposal", "gap"]
    refs: list[str] = Field(min_length=1, max_length=100)


class Narrative(Model):
    risks: list[Item] = Field(max_length=10)
    actions: list[Item] = Field(max_length=10)


class Sections(Model):
    progress: list[Item]
    done: list[Item]
    blockers: list[Item]
    risks: list[Item] = Field(max_length=50)
    actions: list[Item] = Field(max_length=50)
    gaps: list[Item]


class Action(Model):
    expected_revision: int = Field(strict=True, gt=0)


class Reject(Action):
    reason: str = Field(min_length=1, max_length=500)


class Edit(Action):
    expected_state: Literal["draft", "rejected", "approved"]
    sections: Sections
    title: str | None = Field(default=None, min_length=1, max_length=160)


class Finding(Issue):
    blocked: bool
    overdue: bool


class Excerpt(Model):
    model_config = ConfigDict(str_strip_whitespace=False)
    doc_id: str
    version: int
    title: str
    source: str
    project_id: str
    effective: date
    chunk_id: str
    start_char: int
    end_char: int
    excerpt: str


class StepEvidence(Model):
    result: str
    notes: list[str] | None = None
    count: int | None = None
    sources_by_issue: dict[str, list[str]] | None = None


class Report(Model):
    id: UUID
    run_id: UUID
    project_id: str
    sprint_id: int
    creator: str
    title: str
    as_of: date
    mode: str
    revision: int
    state: Literal["draft", "awaiting_review", "approved", "rejected", "sent"]
    complete: bool
    created: datetime
    updated: datetime
    sections: Sections
    evidence: dict[str, Finding | Excerpt | StepEvidence]
    actions: list[str]
    history: list[dict]
    receipt: dict | None
    warnings: list[str]
