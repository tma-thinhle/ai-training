import time
from urllib.parse import urlsplit

import httpx
from pydantic import TypeAdapter

from .analysis import Issue


class Jira:
    def __init__(self, origin: str, project: str, deadline: float, steps: list, transport=None):
        url = urlsplit(origin)
        if (
            not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or url.path not in ("", "/")
            or not (
                url.scheme == "https"
                or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})
            )
        ):
            raise ValueError("Invalid Jira origin")
        self.http = httpx.Client(
            base_url=origin,
            trust_env=False,
            follow_redirects=False,
            transport=transport,
            headers={"X-Allowed-Project": project},
        )
        self.deadline = deadline
        self.project = project
        self.steps = steps

    def sprint(self, sprint: int):
        return self._read(f"/projects/{self.project}/sprints/{sprint}/issues", sprint=sprint)

    def detail(self, key: str):
        import re

        if not re.fullmatch(self.project + r"-[1-9]\d*", key):
            raise PermissionError
        return self._read(f"/issues/{key}", key=key)[0]

    def _read(self, path, *, sprint=None, key=None):
        for attempt in range(1, 4):
            start = time.monotonic()
            step = {
                "name": "dependency" if key else "sprint",
                "attempt": attempt,
                "outcome": "failed",
            }
            try:
                remaining = self.deadline - start
                if remaining <= 0:
                    raise ConnectionError
                with self.http.stream("GET", path, timeout=min(5, remaining)) as response:
                    if response.status_code in (401, 403):
                        raise PermissionError
                    if response.status_code in (429, 502, 503, 504):
                        raise httpx.ReadTimeout("Transient")
                    if response.status_code != 200:
                        raise ConnectionError
                    raw = bytearray()
                    for part in response.iter_bytes(chunk_size=8192):
                        raw.extend(part)
                        if len(raw) > 256000 or time.monotonic() > self.deadline:
                            raise ConnectionError
                issues = (
                    [Issue.model_validate_json(raw)]
                    if key
                    else TypeAdapter(list[Issue]).validate_json(raw)
                )
                if len({item.issue_key for item in issues}) != len(issues):
                    raise ConnectionError
                for item in issues:
                    if (
                        item.project_id != self.project
                        or not item.issue_key.startswith(self.project + "-")
                        or (key and item.issue_key != key)
                        or (sprint and item.sprint_id != sprint)
                    ):
                        raise PermissionError
                step.update(outcome="ok", count=len(issues), sources=[i.issue_key for i in issues])
                return issues
            except (httpx.NetworkError, httpx.TimeoutException):
                if attempt == 3:
                    raise ConnectionError from None
                step["outcome"] = "retry"
                time.sleep(0.1 * attempt)
            except (ValueError, httpx.HTTPError):
                raise ConnectionError from None
            finally:
                step["duration_ms"] = round((time.monotonic() - start) * 1000)
                self.steps.append(step)
