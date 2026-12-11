"""Three scoped tools. Identity and authorization are trusted server callbacks."""

from datetime import date, datetime, timezone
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


class ToolService:
    def __init__(self, *, project_id: str, as_of: date, client: JiraClient,
                 authorize: Callable[[], None], trace: ToolTrace, max_calls: int = 6):
        ProjectArgs(project_key=project_id)
        if type(as_of) is not date or not 1 <= max_calls <= 12:
            raise ValueError("Invalid tool limits/date.")
        self.project_id, self.as_of, self.client = project_id, as_of, client
        self.authorize, self.trace, self.max_calls = authorize, trace, max_calls
        self.calls = 0
        self.evidence = {}
        self.failure = None

    def invoke_json(self, name: str, raw: str) -> dict:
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
            self.trace.append({"tool": name if name in ARGUMENTS else "unknown", "status": "failed",
                               "issue_keys": [], "error_type": "InvalidArguments"})
            raise ValueError("Tool arguments must be valid, unambiguous JSON.") from None
        return self.invoke(name, arguments)

    def invoke(self, name: str, arguments: dict) -> dict:
        # Invalid/foreign arguments never become URL paths or credential headers.
        row = {"tool": name if name in ARGUMENTS else "unknown", "status": "failed", "issue_keys": []}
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
            if name == "get_project_info":
                data = self.client.get_project_info(project).model_dump()
                ref = f"project:{project}"
            elif name == "get_sprint_issues":
                issues = self.client.get_sprint_issues(project, args.sprint_id)
                data = {"project_key": project, "sprint_id": args.sprint_id,
                        **sprint_health(issues, self.as_of)}
                ref = f"sprint:{project}:{args.sprint_id}"
                row["issue_keys"] = [i.issue_key for i in issues]
            else:
                issue = self.client.get_issue_details(args.issue_key, project)
                data = issue_finding(issue, self.as_of)
                ref = f"issue:{issue.issue_key}"
                row["issue_keys"] = [issue.issue_key]
            self.authorize()
            evidence = {"evidence_ref": ref, "tool": name, "arguments": args.model_dump(), "data": data}
            self.evidence[ref] = evidence
            row["status"] = "succeeded"
            return evidence
        except Exception as error:
            self.failure = error
            row["error_type"] = type(error).__name__
            row["issue_keys"] = []
            if isinstance(error, PermissionError):
                row["status"] = "denied"
            raise
        finally:
            self.trace.append(row)
