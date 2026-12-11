# Week 5: Jira analysis

Requirements: [slides 30–31](../slide-deck/course_slides.md#slide-30),
[negative tests](../slide-deck/course_slides.md#slide-43), and the
[assignment](../assignments/W05_START_HERE.md). The pass target is at least 17/20
correct tool selections, sourced issue facts and zero unauthorized reads/writes.

This is a normal `week5` branch in the existing repository, based on the latest
Week 4 commit. The current [Week 4 application](../week4/README.md) is reused:
signup/login/logout, browser pages, RAG, rewriting/reranking, tokens, memberships,
PostgreSQL, model configuration and per-request costs. No old foundation files
or database schema are copied over it.

| Location | Role |
| --- | --- |
| [api.py](api.py) | Jira router using the existing identity and project checks |
| [jira/](jira/README.md) | Three tools, calculations, bounded SDK agent and settings |
| [evaluation/](evaluation/run.py) | Offline plan or explicitly authorized execution |
| [tests/](tests/) | Tool, API, permission, cost and fake-model SDK checks |
| [reports/](reports/README.md) | Dated evidence; old snapshots remain historical records |
| `docs/`, `runs/`, `.secrets/` | Ignored learning notes, generated output and credentials |

## Run

Use the repository's virtual environment. Install `requirements.txt`; the SDK is
pinned to `openai-agents==0.18.3`, compatible with the existing OpenAI 2.54.0
client. The same app serves both weeks:

```powershell
uvicorn app.mock_jira:app --port 8001
# In another terminal:
uvicorn week4.api:app --reload --port 8004
```

Existing Login/Signup/Ask pages and APIs remain available. Jira analysis is an API
route; this increment adds no Jira page. Use existing account/session handling.
The Jira route requires existing PostgreSQL tokens/memberships; it adds no tables,
requires no new migration and never runs setup or model calls on startup.

`POST /analyze-jira` requires a bearer header and this JSON body:

```json
{"project_id":"ALPHA","question":"Analyze sprint 12 blockers and overdue work","as_of":"2026-12-08"}
```

`as_of` is an optional ISO date; omission uses the current UTC date. Freeze it when
comparing fixtures. Extra fields, identity overrides and malformed arguments reject.
The response contains project/date/status and cited tool evidence with exact issue
fields and deterministic flags. `answered`, `refused` and `needs_input` are distinct
from HTTP failures: 401 invalid token, 403 denied access, 404 missing Jira record,
502 invalid/unavailable upstream evidence, 503 disabled/budget/backend failures.

## Explicit model opt-in

[env.example](env.example) lists safe disabled defaults. Private values belong in
the root `.env` or process environment. Week 4's opt-in does not enable this agent.
To execute after explicit spending approval, configure `WEEK5_ENABLE_MODEL_CALLS=1`,
a model, provider key and positive `WEEK5_MAX_REQUESTS`, `WEEK5_MAX_INPUT_TOKENS`,
`WEEK5_MAX_OUTPUT_TOKENS`. Model precedence is `WEEK5_AGENT_MODEL`, then the existing
`WEEK4_ANSWER_MODEL`, then `OPENAI_MODEL`; an explicit blank blocks fallback.
Each output allowance is 1024 tokens, so the total output limit must fit that
reservation before a turn starts. `JIRA_BASE_URL` defaults to local port 8001;
remote HTTP is refused. Flags/configuration do not grant spending approval.

## Offline checks and evaluation

```powershell
python -B -m pytest -q -p no:cacheprovider
python scripts/smoke_test.py
python -m week5.evaluation.run
python -m week5.evaluation.run --mock --output week5/runs/canonical-mock
python -m week5.evaluation.run --mock --suite supplemental --output week5/runs/supplemental-mock
```

The default evaluation command only prints a plan. Mock mode uses a scripted
selector, real tool validation, HTTP serialization and the in-process Jira mock.
It constructs no provider client and makes no database/model calls. Its 20/20
matches establish wiring only. The SDK integration check runs the installed SDK
with a local fake model and no provider requests. It skips if the SDK is absent;
actual model quality still requires a separately authorized evaluation.

Paid evaluation is a separate action after approval, requiring `--execute`,
`--allow-provider` and positive `--max-requests`, `--max-input-tokens`,
`--max-output-tokens`, plus the explicit environment opt-in. The budgets cover
the entire suite. All three denied canonical actors are rejected before model
calls, so real selection metrics retain these as unselected in the fixed 20-case
denominator; permission enforcement is scored separately. Helper evaluations use
trusted fixture identities and existing database memberships; they do not exercise
HTTP bearer authentication. API tests cover that boundary separately.

The canonical 20 cases explicitly name the tool and repeat requests. Preserve them
unchanged. Nine public generated natural-language cases have their own denominator.
Malformed args, injection boundaries, failures, revocation and fabricated evidence
are covered by additional automated tests. They do not substitute for real-model
selection/refusal results, live SQL checks or mentor acceptance.

Packets retain input hashes, per-case outputs, tool traces, pending cases, failures,
ungraded human review fields, request logs and cost totals. A new output directory
is required for every run. User questions/labels never become tool-selection rules
in production. Manual reviews and hidden mentor tests remain separate.

Reports follow `reports/<dataset>/<date>-<purpose>/README.md` with raw `artifacts/`.
Keep each README a fixed record of dataset, method, measured outcomes, costs and
evidence links. Operator instructions stay here; progress/approval notes stay in
ignored `docs/`. [Report index](reports/README.md).
