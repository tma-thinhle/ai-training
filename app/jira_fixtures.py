"""Allowlisted datasets for the synthetic Jira service."""

from datetime import date
from pathlib import Path
from typing import Literal

DatasetKey = Literal["starter", "workflow", "large"]
DATASET_HEADER = "X-Jira-Dataset"
JIRA_DATA = Path(__file__).resolve().parents[1] / "data/jira"
DATASET_FILES = {"starter": JIRA_DATA / "issues.json", "workflow": JIRA_DATA / "workflow_issues.json",
                 "large": JIRA_DATA / "issues_1000.json"}
SPRINT_PAGE_SIZE = 25
WORKFLOW_AS_OF = date(2026, 12, 15)
