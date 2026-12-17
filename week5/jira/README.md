# Read-only Jira analysis

`client.py` sends GET requests to one configured Jira origin. It never follows
redirects. The client sets the teaching mock's `X-Allowed-Project` header for
the project scoped by the tool adapter.
This header remains suitable only for the synthetic local mock.
The workflow dataset also sends `X-Jira-Dataset: workflow`. Successful reads
must confirm that selection, so an older mock cannot silently serve starter data.

`tools.py` defines `get_project_info`, `get_sprint_issues`, `get_issue_details`,
`check_sprint_dependencies`, and `export_sprint_issues_csv` with strict Pydantic arguments.
Scope is bound by the server;
model arguments cannot change identity or grant another project. Every read checks
authorization before and after HTTP. Returned keys/project/sprint and data shape
must match the request. The API checks the demo switch and selected project
before running the agent, then applies the same request scope throughout.

The operations are explicit methods on one `RequestContext`, which holds
the project, date, Jira client, budget and collected evidence. The SDK binds these
methods directly. Shared `_read` and `_save` helpers handle repeated checks;
`invoke`/`invoke_json` remain only as adapters for scripted evaluations and tests.

`analysis.py` computes flags using an explicit calendar date. An issue is overdue
when unfinished and its due date is earlier than `as_of`; due today is not overdue.
An unfinished issue is blocked when its status is `Blocked` or its blocker field
contains text. Done issues have neither flag. Missing dates stay unknown, not
overdue. Empty sprints return an empty list with zero counts.

`agent.py` uses one OpenAI Agents SDK agent with function tools and structured
decisions. The model writes an answer based on its selected evidence. Python
validates the evidence references and includes the original snapshots and computed
flags. Unknown, duplicate and inconsistent references fail. Python supplies the
chat messages for refusals and clarification requests.
Tool text is explicitly untrusted. Real-model refusal and selection quality need
separate execution; mocked tests do not measure these behaviors in a model.

`runtime.py` contains model-call metering, budget checks and the SDK model adapter.
They are separate from the tool/conversation flow in `agent.py`.

Jira timeouts and 429/502/503/504 responses have at most three attempts. For 429,
all four Jira reads honor `Retry-After` in seconds or as an HTTP date, with at most
five seconds of cumulative rate-limit wait per read. Missing or invalid headers
use the short backoff. Permanent errors and redirects have no retries. The list API caps
sprint pages at 25 summaries. The agent receives the first page and total.
Details require an exact issue key, and the shared request budget permits six
reads. The download API checks the current demo authorization and obtains the full
CSV from the mock. Only the row count and up to five preview rows reach the model.
The mock builds the CSV directly from the scoped local fixture. The download fails
if its count differs from the preview. SDK turns have explicit request/input/output limits; model
calls have no automatic provider retries. Failure is distinct from a valid empty
result, refusal or request for clarification.

The standalone app in [../api.py](../api.py) takes the demo authorization and
project from the request. Cost logging, token estimates and the price snapshot
live in `../infra/`. Settings load the repository-root `.env` and explicit process
environment values. No database or other week's app is involved.

Never connect Week 5 to Week 4. Refer to Week 4's logic only if the user explicitly
asks; a teaching reference is not permission to share runtime code or resources.

SDK tracing/export is disabled. Local `tools.jsonl` records validated IDs, tool
names, outcome and returned issue keys, omitting raw user/model text and secrets.
Logging failure stops later work. SDK model turns share the existing cost logger.
The SDK normalizes usage and omits some raw billing fields: unavailable request IDs,
reported model and cache details stay unknown; the requested model and explicitly
requested default service tier supply the estimate. Token reservations include
schemas/history plus estimated framing. They are bounds on later work, not an exact
invoice or a guarantee against a single request's token overage. Unknown usage or
an overage stops the run.

[Week 5 commands and configuration](../README.md).
