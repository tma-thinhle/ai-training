"""Three scoped tools. Identity and authorization are trusted server callbacks."""

from datetime import date, datetime, timezone
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Callable

from .analysis import issue_finding, sprint_health
from .client import JiraClient
from .models import IssueArgs, ProjectArgs, SprintArgs

ARGUMENTS = {"get_project_info": ProjectArgs, "get_sprint_issues": SprintArgs,
             "get_issue_details": IssueArgs}
DESCRIPTIONS = {
    "get_project_info": "Read the authorized project's identity and total issue count.",
    "get_sprint_issues": "Read all issues in the specified sprint and compute overdue/blocker evidence.",
    "get_issue_details": "Read one existing issue by its exact key and compute its flags.",
}


class ToolLimitError(RuntimeError):
    pass


class TraceError(RuntimeError):
    pass


class ToolTrace:
    def __init__(self, path: Path):
        self.path = path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.open("x", encoding="utf-8").close()
        except OSError:
            raise TraceError("Tool tracing could not be initialized.") from None

    def append(self, row: dict):
        try:
            with self.path.open("a", encoding="utf-8") as output:
                output.write(json.dumps({"at_utc": datetime.now(timezone.utc).isoformat(), **row}) + "\n")
        except OSError:
            raise TraceError("Tool trace could not be saved.") from None


class RequestContext:
    """One request's scope, Jira connection, limits and collected evidence."""
    def __init__(self, *, project_id: str, as_of: date, jira_client: JiraClient,
                 authorize: Callable[[], None], trace: ToolTrace, max_calls: int = 6, budget=None,
                 on_activity: Callable[[dict], None] | None = None):
        ProjectArgs(project_key=project_id)
        if type(as_of) is not date or not 1 <= max_calls <= 12:
            raise ValueError("Invalid tool limits/date.")
        self.project_id, self.as_of, self.jira_client = project_id, as_of, jira_client
        self.budget = budget
        self.on_activity = on_activity
        self.authorize, self.trace, self.max_calls = authorize, trace, max_calls
        self.calls = 0
        self.evidence = {}
        self.failure = None

    def parse_arguments(self, name: str, raw: str) -> dict:
        """Reject ambiguous JSON before calling a tool or building a URL."""
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate tool argument.")
                result[key] = value
            return result
        try:
            if not isinstance(raw, str) or len(raw) > 4096:
                raise ValueError("Tool arguments are too large.")
            arguments = json.loads(raw, object_pairs_hook=unique)
        except (ValueError, TypeError):
            self.calls += 1
            self.failure = self.failure or ValueError("Tool arguments must be valid, unambiguous JSON.")
            self._append_trace({"tool": name if name in ARGUMENTS else "unknown", "status": "failed",
                               "issue_keys": [], "error_type": "InvalidArguments"})
            raise self.failure from None
        return self._validated_arguments(name, arguments)

    def _validated_arguments(self, name: str, arguments: dict) -> dict:
        """Check shapes before unpacking arguments into a named Python method."""
        try:
            if name not in ARGUMENTS:
                raise ValueError("Unknown read-only tool.")
            return ARGUMENTS[name].model_validate(arguments).model_dump()
        except ValueError as error:
            self.calls += 1
            self.failure = self.failure or error
            self._append_trace({"tool": name if name in ARGUMENTS else "unknown",
                "status": "failed", "issue_keys": [], "error_type": type(self.failure).__name__})
            raise self.failure

    def invoke(self, name: str, arguments: dict) -> dict:
        """Evaluation adapter. The SDK calls the three named methods directly."""
        methods = {"get_project_info": self.get_project_info,
                   "get_sprint_issues": self.get_sprint_issues,
                   "get_issue_details": self.get_issue_details}
        args = self._validated_arguments(name, arguments)
        return methods[name](**args)

    def invoke_json(self, name: str, raw: str) -> dict:
        return self.invoke(name, self.parse_arguments(name, raw))

    def get_project_info(self, project_key: str) -> dict:
        with self._read("get_project_info", {"project_key": project_key}) as row:
            data = self.jira_client.get_project_info(project_key).model_dump()
            return self._save(row, f"project:{project_key}", data)

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> dict:
        arguments = {"project_key": project_key, "sprint_id": sprint_id}
        with self._read("get_sprint_issues", arguments) as row:
            issues = self.jira_client.get_sprint_issues(project_key, sprint_id)
            data = {**arguments, **sprint_health(issues, self.as_of)}
            row["issue_keys"] = [issue.issue_key for issue in issues]
            return self._save(row, f"sprint:{project_key}:{sprint_id}", data)

    def get_issue_details(self, issue_key: str) -> dict:
        with self._read("get_issue_details", {"issue_key": issue_key}) as row:
            issue = self.jira_client.get_issue_details(issue_key, self.project_id)
            row["issue_keys"] = [issue.issue_key]
            return self._save(row, f"issue:{issue.issue_key}", issue_finding(issue, self.as_of))

    def _save(self, row: dict, ref: str, data: dict) -> dict:
        self.authorize()
        evidence = {"evidence_ref": ref, "tool": row["tool"],
                    "arguments": row["arguments"], "data": data}
        self.evidence[ref] = evidence
        row["status"] = "succeeded"
        return evidence

    def _append_trace(self, row: dict):
        try:
            self.trace.append(row)
        except Exception as error:
            self.failure = error
            raise

    @contextmanager
    def _read(self, name: str, arguments: dict):
        """Shared checks and tracing around each explicit read-only operation."""
        # Invalid/foreign arguments never become URL paths or credential headers.
        row = {"tool": name if name in ARGUMENTS else "unknown", "status": "failed", "issue_keys": []}
        activity = None
        try:
            if self.failure is not None:
                raise self.failure
            if self.calls >= self.max_calls:
                raise ToolLimitError("Tool call limit reached.")
            self.calls += 1
            if name not in ARGUMENTS:
                raise ValueError("Unknown read-only tool.")
            args = ARGUMENTS[name].model_validate(arguments)
            row["arguments"] = args.model_dump()
            project = (args.issue_key.rsplit("-", 1)[0] if isinstance(args, IssueArgs) else args.project_key)
            if project != self.project_id:
                raise PermissionError("Project access denied.")
            self.authorize()
            if self.on_activity is not None:
                activity = {"type": "tool", "id": self.calls, "tool": name, "inputs": row["arguments"]}
                self.on_activity({**activity, "status": "started"})
            yield row
        except Exception as error:
            self.failure = error
            row["error_type"] = type(error).__name__
            row["issue_keys"] = []
            if isinstance(error, PermissionError):
                row["status"] = "denied"
            raise
        finally:
            self._append_trace(row)
            if activity is not None:
                status = "succeeded" if row["status"] == "succeeded" else "failed"
                self.on_activity({**activity, "status": status, "issue_count": len(row["issue_keys"])})
