# Week 5: standalone Jira analysis agent

Requirements: [slides 30–31](../slide-deck/course_slides.md#slide-30),
[negative tests](../slide-deck/course_slides.md#slide-43), and the
[assignment](../assignments/W05_START_HERE.md). Target: at least 17/20 correct
tool selections, sourced issue facts and zero unauthorized reads/writes.

## Separation rule

Week 5 is its own application. Never connect it to Week 4: no imports, shared
application/router, authentication, database, or model fallbacks. Week 5 reads
its settings and the OpenAI key from the repository-root `.env`.
Refer to Week 4's logic only when the user explicitly asks for that
reference. A teaching reference is not permission to integrate the apps.

Week 5 owns its API, web UI, access registry, settings, token estimates and cost logs.
It needs no PostgreSQL, migrations, RAG, or other week's application.
The repository's synthetic Jira mock and course fixtures remain the lab inputs.

| Location | Role |
| --- | --- |
| [api.py](api.py) | Standalone FastAPI app and /analyze-jira endpoint |
| [web/](web/) | Jira analysis page and expandable activity |
| [auth.py](auth.py) | Local lab bearer tokens and project grants |
| [jira/](jira/README.md) | Three tools, calculations, bounded SDK agent |
| [infra/](infra/) | Week 5-owned token estimates, cost logger and price snapshot |
| [evaluation/](evaluation/run.py) | Plan, scripted checks, explicitly enabled model evaluation |
| [tests/](tests/) | Tools, API, authorization, isolation and SDK checks |
| [reports/](reports/README.md) | Dated evidence; historical results are not current verification |

Ignored directories: docs/ for learning notes, runs/ for generated output,
.secrets/ for the token registry.

## Follow one request

Read these in order; each step has one job:

1. `api.py:analyze_jira` checks access and calls `run_analysis`.
2. `api.py:request_resources` prepares the model/Jira clients, logs and one
   `RequestContext`; it closes resources even when setup or execution fails.
3. `jira/agent.py:analyze` starts `sdk_execute`, which configures the three tools
   and calls the SDK runner. The model requests a tool or returns a decision.
4. `jira/tools.py:RequestContext` exposes three explicit methods:
   `get_project_info`, `get_sprint_issues`, `get_issue_details`. Each method reads
   Jira through `jira/client.py`; `jira/analysis.py` calculates flags and counts.
   Shared `_read`/`_save` helpers enforce scope, limits, authorization and tracing.
5. The tool stores evidence in `context.evidence` and returns the same evidence
   to the model. The runner repeats until a final decision or a limit/error.
6. `jira/agent.py:render` validates the model's evidence references and builds
   the API response from the saved records. It does not generate prose.

`jira/runtime.py` handles model-call budgets and cost accounting. It supports the
conversation but can be skipped when first reading the main flow. Tool-name
dispatch via `context.invoke` is only an evaluation adapter; the SDK binds the
three named methods directly. `models.py` defines the input/output shapes.

## Setup and run

Run from the repository root. Use an existing virtual environment or create a
fresh one. Week 5's dependency file does not install other weeks' stacks.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
pip install -r week5/requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m week5.auth create --user linh --project ALPHA
```

The last command prints a new bearer token once. Save it privately. Only its
SHA-256 hash, user ID and project grants are stored in week5/.secrets/tokens.json.
For multiple projects repeat --project. No default token or implicit membership
exists. Revoke all of a user's tokens with:

```powershell
python -m week5.auth revoke --user linh
```

The registry is a local, operator-managed teaching mechanism. It has no public
signup endpoint or automatic expiry; revoke tokens explicitly. Keep it private.
Changes take effect on the next authorization check, including during requests.

Start the two lab services in separate terminals:

```powershell
uvicorn app.mock_jira:app --port 8001
uvicorn week5.api:app --reload --port 8006
```

Open http://127.0.0.1:8006/jira/ and connect with the generated bearer token.
Pick an authorized project and ask a question. Activity appears as Jira tools
run. Expand it to see the tool names and inputs. The page keeps the token in
memory until disconnect or reload. The API docs are at http://127.0.0.1:8006/docs.

Sprint answers show total, blocked, and overdue counts. Expand **View Jira
source** on a finding to see Jira’s issue key, status, due date, and blocker note
alongside the flags calculated for the analysis date.

**Demo cases** sends sample questions through the same model and tool flow as
typed questions. The model can refuse a cross-project question directly. If
it tries to read outside the selected project, the backend denies the read.
The write example uses the same read-only agent. In the timeout example, the
model still chooses the tool, and the Jira transport simulates timeouts so the
activity can show the real retries. Demo questions use the configured model
and count toward provider usage.
No provider calls, token creation, database connections or setup run at startup.

## Model settings

Edit the repository-root `.env`. Calls are disabled by default.
After separately approving spending, supply OPENAI_API_KEY, an explicit
WEEK5_AGENT_MODEL, WEEK5_ENABLE_MODEL_CALLS=1, and positive WEEK5_MAX_REQUESTS,
WEEK5_MAX_INPUT_TOKENS, WEEK5_MAX_OUTPUT_TOKENS. Process environment values override
this file, including explicit blanks. Other weeks' model flags/names and
OPENAI_MODEL are not used as fallbacks.

Request ceilings: 8 model turns, 100000 input tokens, 8192 output tokens. Each
model turn reserves 1024 output tokens; the budget must fit that allowance.
The tool service permits at most six calls. Estimates are not invoices.
infra/pricing.json is a dated local snapshot; unknown model prices stay unknown.
JIRA_BASE_URL defaults to local port 8001; remote HTTP is refused.
Flags and settings do not themselves grant spending approval.

## Request and response

POST /analyze-jira requires Authorization: Bearer <token> and:

```json
{"project_id":"ALPHA","question":"Analyze sprint 12 blockers and overdue work","as_of":"2026-12-13"}
```

as_of is an optional ISO date; omission uses the current UTC date. Freeze it for
comparisons. Extra fields, identity overrides and malformed arguments reject.
The response contains project/date/status and validated tool evidence with original
issue fields and Python-calculated flags. The model selects evidence references;
this implementation does not generate a prose summary.

The browser uses GET /jira-projects for the token holder's project choices and
POST /analyze-jira/stream for newline-delimited JSON. The stream emits tool
start and finish events for authorized reads, followed by the same analysis
response or a safe error. Both routes use the same bearer token.

answered, refused, needs_input differ from failures: 401 invalid token,
403 denied access, 404 missing Jira record, 502 unusable upstream evidence,
503 disabled/budget/configuration/backend failure. Jira access is read-only.

## Checks and evaluation

```powershell
python -B -m pytest -q -p no:cacheprovider week5/tests tests/test_mock_jira.py
python scripts/smoke_test.py
python -m week5.evaluation.run
python -m week5.evaluation.run --mock --output week5/runs/canonical-mock
python -m week5.evaluation.run --mock --suite supplemental --output week5/runs/supplemental-mock
```

tiktoken may download encoding data on first use; later use is cached.
No model calls occur in these checks. SDK checks use fake models/local HTTP;
they skip if the SDK is absent. Default evaluation only prints a plan.
Mock mode uses a scripted selector and the actual in-process Jira mock. A 20/20
scripted result verifies wiring, not model quality. Isolation tests block imports
of other weeks while loading this app and its evaluation runner.

Real evaluation requires separately approved spending, --execute,
--allow-provider, positive --max-requests, --max-input-tokens,
--max-output-tokens, and the environment opt-in. Budgets cover the entire suite.
Create local grants for authorized canonical actors: linh/ALPHA, minh/BETA and
hoa/GAMMA. Never grant week5-denied-reader access. The runner checks the local
registry directly; it does not exercise HTTP bearer auth. API tests cover that
boundary. Denied cases remain in the fixed 20-case denominator even if blocked
before a model call.

Keep canonical fixtures unchanged. Nine supplemental natural-language cases have
their own denominator. Neither public suite replaces hidden mentor assessments.
Packets keep hashes, traces, outputs, failures, pending cases, costs and ungraded
human review fields. Every run requires a new output directory.
Reports use reports/<dataset>/<date>-<purpose>/README.md with raw artifacts/.
Historical integrated reports describe the retired architecture only.
