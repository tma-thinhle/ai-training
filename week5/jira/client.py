"""Fixed-origin GET-only mock Jira adapter with small, bounded retries."""

import json
import time
from typing import Callable
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.jira_fixtures import DATASET_FILES, DATASET_HEADER, DatasetKey
from .models import Issue, ProjectInfo

MAX_RESPONSE_BYTES = 256000


class JiraUnavailable(RuntimeError):
    pass


class JiraRetryExhausted(JiraUnavailable):
    def __init__(self, attempts: int):
        self.attempts = attempts
        super().__init__(f"Jira did not respond after {attempts} attempts.")


class JiraNotFound(LookupError):
    pass


class JiraClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8001", *, transport=None, sleep=time.sleep,
                 on_retry: Callable[[int], None] | None = None, dataset: DatasetKey = "starter"):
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

    def _get(self, path: str, project: str):
        for attempt in range(3):
            try:
                with self.http.stream("GET", path, headers={"X-Allowed-Project": project}) as response:
                    if response.status_code == 403:
                        raise PermissionError("Project access denied.")
                    if response.status_code == 404:
                        raise JiraNotFound("Jira record not found.")
                    if response.status_code in (429, 502, 503, 504):
                        raise httpx.ReadTimeout("Retryable Jira response.")
                    if response.status_code != 200:
                        raise JiraUnavailable("Jira returned an unusable response.")
                    if self.dataset != "starter" and response.headers.get(DATASET_HEADER) != self.dataset:
                        raise JiraUnavailable("Jira did not confirm the requested dataset.")
                    content = bytearray()
                    for part in response.iter_bytes(chunk_size=8192):
                        content.extend(part)
                        if len(content) > MAX_RESPONSE_BYTES:
                            raise JiraUnavailable("Jira response is too large.")
                    return json.loads(content)
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == 2:
                    raise JiraRetryExhausted(attempt + 1) from None
                if self.on_retry is not None:
                    self.on_retry(attempt + 1)
                self.sleep(0.1 * (attempt + 1))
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

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> list[Issue]:
        try:
            raw = self._get(f"/projects/{project_key}/sprints/{sprint_id}/issues", project_key)
            if not isinstance(raw, list) or len(raw) > 200:
                raise ValueError("Expected a bounded issue list.")
            issues = [Issue.model_validate(item) for item in raw]
            if (any(i.project_id != project_key or i.sprint_id != sprint_id
                    or i.issue_key.rsplit("-", 1)[0] != project_key for i in issues)
                    or len({i.issue_key for i in issues}) != len(issues)):
                raise ValueError("Unexpected or duplicate issue.")
            return issues
        except (ValidationError, ValueError):
            raise JiraUnavailable("Jira sprint data is invalid.") from None

    def get_issue_details(self, issue_key: str, project_key: str) -> Issue:
        try:
            issue = Issue.model_validate(self._get(f"/issues/{issue_key}", project_key))
            if issue.issue_key != issue_key or issue.project_id != project_key:
                raise ValueError("Unexpected issue.")
            return issue
        except (ValidationError, ValueError):
            raise JiraUnavailable("Jira issue data is invalid.") from None
