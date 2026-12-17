"""Scoped tools. Identity and authorization are trusted server callbacks."""

from datetime import date, datetime, timezone
from contextlib import contextmanager
import json
from pathlib import Path
from time import perf_counter
from typing import Callable

from .analysis import issue_finding, sprint_health
from .client import JiraClient, JiraNotFound, JiraRateLimited, JiraRetryExhausted
from .models import IssueArgs, ProjectArgs, SprintArgs

ARGUMENTS = {"get_project_info": ProjectArgs, "get_sprint_issues": SprintArgs,
             "get_issue_details": IssueArgs, "export_sprint_issues_csv": SprintArgs,
             "check_sprint_dependencies": SprintArgs}
DESCRIPTIONS = {
    "get_project_info": "Read the authorized project's identity and total issue count.",
    "get_sprint_issues": "Read the sprint total and up to 25 issue summaries with overdue/blocker flags.",
    "get_issue_details": "Read one existing issue by its exact key and compute its flags.",
    "export_sprint_issues_csv": "Offer a CSV download when asked for full details of all issues in a sprint.",
    "check_sprint_dependencies": "Find out whether the prerequisite issues a sprint is waiting on are done. "
                                  "Reads the sprint and checks the statuses of its linked dependencies.",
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
                 on_activity: Callable[[dict], None] | None = None, first_tool: str | None = None):
        ProjectArgs(project_key=project_id)
        if type(as_of) is not date or not 1 <= max_calls <= 12:
            raise ValueError("Invalid tool limits/date.")
        self.project_id, self.as_of, self.jira_client = project_id, as_of, jira_client
        self.budget = budget
        self.on_activity = on_activity
        self.first_tool = first_tool
        self.authorize, self.trace, self.max_calls = authorize, trace, max_calls
        self.calls = 0
        self.activity_id = 0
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
        """Evaluation adapter. The SDK calls the named methods directly."""
        args = self._validated_arguments(name, arguments)
        return getattr(self, name)(**args)

    def invoke_json(self, name: str, raw: str) -> dict:
        return self.invoke(name, self.parse_arguments(name, raw))

    def get_project_info(self, project_key: str) -> dict:
        with self._read("get_project_info", {"project_key": project_key}) as row:
            data = self.jira_client.get_project_info(project_key).model_dump()
            return self._save(row, f"project:{project_key}", data)

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> dict:
        arguments = {"project_key": project_key, "sprint_id": sprint_id}
        with self._read("get_sprint_issues", arguments) as row:
            page = self.jira_client.get_sprint_issues(project_key, sprint_id)
            data = {**arguments, "total": page.total, **sprint_health(page.issues, self.as_of)}
            row["issue_keys"] = [issue.issue_key for issue in page.issues]
            return self._save(row, f"sprint:{project_key}:{sprint_id}", data)

    def export_sprint_issues_csv(self, project_key: str, sprint_id: int) -> dict:
        arguments = {"project_key": project_key, "sprint_id": sprint_id}
        with self._read("export_sprint_issues_csv", arguments) as row:
            page = self.jira_client.get_sprint_issues(project_key, sprint_id)
            preview = [{"issue_key": issue.issue_key, "summary": issue.summary, "status": issue.status}
                       for issue in page.issues[:5]]
            row["issue_keys"] = [item["issue_key"] for item in preview]
            return self._save(row, f"export:{project_key}:{sprint_id}",
                              {"row_count": page.total, "preview": preview})

    def check_sprint_dependencies(self, project_key: str, sprint_id: int) -> dict:
        arguments = {"project_key": project_key, "sprint_id": sprint_id}
        cached = self.evidence.get(f"sprint:{project_key}:{sprint_id}")
        with self._read("check_sprint_dependencies", arguments, charge_read=cached is None) as row:
            steps = row["steps"] = []
            if cached is None:
                with self._trace_step(steps, "read_sprint"):
                    page = self.jira_client.get_sprint_issues(project_key, sprint_id)
                sprint = {"total": page.total, **sprint_health(page.issues, self.as_of)}
            else:
                steps.append({"step": "read_sprint", "status": "reused"})
                sprint = cached["data"]
            blocked = sprint["blocked_issue_keys"]
            dependencies = {}
            unchecked_blockers = []
            # Reserve room for independent dependency reads within the shared budget.
            for key in blocked[:2]:
                if self.calls >= self.max_calls:
                    steps.append({"step": "read_blocker", "issue_key": key, "status": "skipped",
                                  "reason": "read limit reached"})
                    break
                self.calls += 1
                self.authorize()
                try:
                    with self._trace_step(steps, "read_blocker", key):
                        issue = self.jira_client.get_issue_details(key, project_key)
                        self.authorize()
                except (JiraNotFound, JiraRetryExhausted):
                    unchecked_blockers.append(key)
                    continue
                dependencies[key] = issue.dependency_keys
            results = []
            for key in dict.fromkeys(key for keys in dependencies.values() for key in keys):
                result = {"issue_key": key, "status": None}
                if not key.startswith(project_key + "-"):
                    result["reason"] = "outside the selected project"
                elif self.calls >= self.max_calls:
                    result["reason"] = "read limit reached"
                else:
                    self.calls += 1
                    self.authorize()
                    try:
                        with self._trace_step(steps, "read_dependency", key) as step:
                            status = self.jira_client.get_issue_details(key, project_key).status
                            self.authorize()
                            step["jira_status"] = result["status"] = status
                    except JiraRateLimited:
                        result["reason"] = "Jira rate limit reached"
                    except JiraRetryExhausted:
                        result["reason"] = "Jira timed out or stayed unavailable"
                    except JiraNotFound:
                        result["reason"] = "issue not found"
                if result.get("reason") in ("outside the selected project", "read limit reached"):
                    step = {"step": "read_dependency", "status": "skipped", "reason": result["reason"]}
                    if key.startswith(project_key + "-"):
                        step["issue_key"] = key
                    steps.append(step)
                results.append(result)
            row["issue_keys"] = [item["issue_key"] for item in results if item["status"]]
            return self._save(row, f"dependencies:{project_key}:{sprint_id}", {
                "blockers_checked": list(dependencies), "blockers_unchecked": unchecked_blockers + [
                    key for key in blocked if key not in dependencies and key not in unchecked_blockers],
                "sprint_preview_only": sprint["total"] > len(sprint["issues"]), "dependencies": results})

    @contextmanager
    def _trace_step(self, steps: list, name: str, issue_key: str | None = None):
        started = perf_counter()
        step = {"step": name, "status": "succeeded"}
        if issue_key:
            step["issue_key"] = issue_key
        try:
            yield step
        except Exception as error:
            step.update(status="failed", error_type=type(error).__name__)
            if isinstance(error, JiraRetryExhausted):
                step["attempts"] = error.attempts
            raise
        finally:
            step["duration_ms"] = round((perf_counter() - started) * 1000)
            steps.append(step)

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
    def _read(self, name: str, arguments: dict, *, charge_read: bool = True):
        """Shared checks and tracing around each explicit read-only operation."""
        # Invalid/foreign arguments never become URL paths or credential headers.
        row = {"tool": name if name in ARGUMENTS else "unknown", "status": "failed", "issue_keys": []}
        activity = None
        try:
            if self.failure is not None:
                raise self.failure
            if self.calls >= self.max_calls:
                raise ToolLimitError("Tool call limit reached.")
            self.calls += int(charge_read)
            if name not in ARGUMENTS:
                raise ValueError("Unknown read-only tool.")
            args = ARGUMENTS[name].model_validate(arguments)
            row["arguments"] = args.model_dump()
            project = (args.issue_key.rsplit("-", 1)[0] if isinstance(args, IssueArgs) else args.project_key)
            if project != self.project_id:
                raise PermissionError("Project access denied.")
            self.authorize()
            if self.on_activity is not None:
                self.activity_id += 1
                activity = {"type": "tool", "id": self.activity_id, "tool": name, "inputs": row["arguments"]}
                self.on_activity({**activity, "status": "started"})
            yield row
        except Exception as error:
            self.failure = error
            row["error_type"] = type(error).__name__
            row["issue_keys"] = []
            if isinstance(error, PermissionError):
                row["status"] = "denied"
                row.pop("steps", None)
            raise
        finally:
            self._append_trace(row)
            if activity is not None:
                status = "succeeded" if row["status"] == "succeeded" else "failed"
                self.on_activity({**activity, "status": status, "issue_count": len(row["issue_keys"])})
