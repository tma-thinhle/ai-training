"""Fixed-origin GET-only mock Jira adapter with small, bounded retries."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import math
import time
from typing import Callable
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.jira_fixtures import DATASET_FILES, DATASET_HEADER, SPRINT_PAGE_SIZE, DatasetKey
from .models import Issue, ProjectInfo, SprintPage

MAX_RESPONSE_BYTES = 256000
MAX_RATE_LIMIT_WAIT = 5


class JiraUnavailable(RuntimeError):
    pass


class JiraRetryExhausted(JiraUnavailable):
    def __init__(self, attempts: int):
        self.attempts = attempts
        super().__init__(f"Jira did not respond after {attempts} attempts.")


class JiraRateLimited(JiraRetryExhausted):
    def __init__(self, attempts: int, retry_after: int | None):
        super().__init__(attempts)
        self.retry_after = retry_after


class JiraNotFound(LookupError):
    pass


def retry_after_seconds(value: str | None) -> int | None:
    if value is None:
        return None
    value = value.strip()
    if value.isascii() and value.isdecimal():
        # Very large delays exceed the wait budget regardless of their exact value.
        digits = value.lstrip("0") or "0"
        return int(digits) if len(digits) <= 9 else 10**9
    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            return None
        return max(0, math.ceil((retry_at - datetime.now(timezone.utc)).total_seconds()))
    except (ValueError, OverflowError):
        return None


class JiraClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8001", *, transport=None, sleep=time.sleep,
                 on_retry: Callable[[int, float, str], None] | None = None, dataset: DatasetKey = "starter"):
        if dataset not in DATASET_FILES:
            raise ValueError("Unknown Jira dataset.")
        parsed = urlsplit(base_url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            raise ValueError("Jira URL must be an origin without credentials or a path.")
        if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Non-loopback Jira requires HTTPS.")
        self.http = httpx.Client(base_url=base_url, timeout=httpx.Timeout(5),
                                 follow_redirects=False, trust_env=False, transport=transport,
                                 headers={DATASET_HEADER: dataset} if dataset != "starter" else None)
        self.sleep = sleep
        self.on_retry = on_retry
        self.dataset = dataset

    def close(self):
        self.http.close()

    def _wait_before_retry(self, attempt: int, delay: float, reason: str):
        if self.on_retry is not None:
            self.on_retry(attempt, delay, reason)
        self.sleep(delay)

    def _get(self, path: str, project: str, *, csv_rows: int | None = None):
        remaining_wait = MAX_RATE_LIMIT_WAIT
        for attempt in range(3):
            try:
                with self.http.stream("GET", path, headers={"X-Allowed-Project": project}) as response:
                    if response.status_code == 403:
                        raise PermissionError("Project access denied.")
                    if response.status_code == 404:
                        raise JiraNotFound("Jira record not found.")
                    if response.status_code == 429:
                        raise JiraRateLimited(attempt + 1, retry_after_seconds(response.headers.get("Retry-After")))
                    if response.status_code in (502, 503, 504):
                        raise httpx.ReadTimeout("Retryable Jira response.")
                    if response.status_code != 200:
                        raise JiraUnavailable("Jira returned an unusable response.")
                    if self.dataset != "starter" and response.headers.get(DATASET_HEADER) != self.dataset:
                        raise JiraUnavailable("Jira did not confirm the requested dataset.")
                    maximum = MAX_RESPONSE_BYTES if csv_rows is None else 8_000_000
                    content = bytearray()
                    for part in response.iter_bytes(chunk_size=8192):
                        content.extend(part)
                        if len(content) > maximum:
                            raise JiraUnavailable("Jira response is too large.")
                    if csv_rows is not None:
                        if (response.headers.get("X-Issue-Count") != str(csv_rows)
                                or not response.headers.get("Content-Type", "").startswith("text/csv")):
                            raise JiraUnavailable("The CSV does not match the requested export.")
                        return bytes(content)
                    return json.loads(content)
            except JiraRateLimited as error:
                delay = error.retry_after if error.retry_after is not None else 0.1 * (attempt + 1)
                if attempt == 2 or delay > remaining_wait:
                    raise
                remaining_wait -= delay
                self._wait_before_retry(attempt + 1, delay, "rate_limit")
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == 2:
                    raise JiraRetryExhausted(attempt + 1) from None
                self._wait_before_retry(attempt + 1, 0.1 * (attempt + 1), "unavailable")
            except (httpx.HTTPError, ValueError):
                raise JiraUnavailable("Jira returned an unusable response.") from None

    def get_project_info(self, project_key: str) -> ProjectInfo:
        try:
            result = ProjectInfo.model_validate(self._get(f"/projects/{project_key}", project_key))
            if result.project_key != project_key:
                raise ValueError("Unexpected project.")
            return result
        except (ValidationError, ValueError):
            raise JiraUnavailable("Jira project data is invalid.") from None

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> SprintPage:
        try:
            raw = self._get(f"/projects/{project_key}/sprints/{sprint_id}/issues", project_key)
            page = SprintPage.model_validate(raw)
            issues = page.issues
            if (len(issues) != min(page.total, SPRINT_PAGE_SIZE)
                    or any(i.project_id != project_key or i.sprint_id != sprint_id
                    or i.issue_key.rsplit("-", 1)[0] != project_key for i in issues)
                    or len({i.issue_key for i in issues}) != len(issues)):
                raise ValueError("Unexpected or duplicate issue.")
            return page
        except (ValidationError, ValueError):
            raise JiraUnavailable("Jira sprint data is invalid.") from None

    def export_sprint_csv(self, project_key: str, sprint_id: int, rows: int) -> bytes:
        return self._get(f"/projects/{project_key}/sprints/{sprint_id}/export.csv", project_key, csv_rows=rows)

    def get_issue_details(self, issue_key: str, project_key: str) -> Issue:
        try:
            issue = Issue.model_validate(self._get(f"/issues/{issue_key}", project_key))
            if issue.issue_key != issue_key or issue.project_id != project_key:
                raise ValueError("Unexpected issue.")
            return issue
        except (ValidationError, ValueError):
            raise JiraUnavailable("Jira issue data is invalid.") from None
