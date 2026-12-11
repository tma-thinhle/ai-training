# Read-only Jira analysis

`client.py` sends GET requests to one configured Jira origin. It never follows
redirects or forwards application bearer tokens. Only the trusted tool adapter
sets the teaching mock's `X-Allowed-Project` header after real membership checks.
This header remains suitable only for the synthetic local mock.

`tools.py` defines exactly `get_project_info`, `get_sprint_issues` and
`get_issue_details`, with strict Pydantic arguments. Scope is bound by the server;
model arguments cannot change identity or grant another project. Every read checks
authorization before and after HTTP. Returned keys/project/sprint and data shape
must match the request. Each API request also rechecks its bearer token before
each model turn, before/after tools, and before returning results.

`analysis.py` computes flags using an explicit calendar date. An issue is overdue
when unfinished and its due date is earlier than `as_of`; due today is not overdue.
An unfinished issue is blocked when its status is `Blocked` or its blocker field
contains text. Done issues have neither flag. Missing dates stay unknown, not
overdue. Empty sprints return an empty list with zero counts.

`agent.py` uses one OpenAI Agents SDK agent with three function tools and structured
decisions. The model chooses evidence references. Python returns only validated
source snapshots and computed flags, so the model cannot add issue fields or claim
that it performed a write. Unknown, duplicate and inconsistent references fail.
Write/secret requests should be refused; missing IDs should request clarification.
Tool text is explicitly untrusted. Real-model refusal and selection quality need
separate execution; mocked tests do not measure these behaviors in a model.

Jira timeouts and 429/502/503/504 responses have at most three attempts, with two
small waits. Permanent errors and redirects have no retries. Reads use a five-second
HTTP timeout, at most 200 issues and a bounded response body. There are at most six
tool calls per request. SDK turns have explicit request/input/output limits; model
calls have no automatic provider retries. Failure is distinct from a valid empty
result, refusal or request for clarification.

The router in [../api.py](../api.py) receives the current Week 4 bearer and
membership checks. Database settings, cost logging and price snapshots come from
`week4/infra/`. The original `/ask` flow, web routes and schema remain in place.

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
