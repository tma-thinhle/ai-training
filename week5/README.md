# Week 5: standalone Jira analysis agent

Requirements: [slides 30–31](../slide-deck/course_slides.md#slide-30),
[negative tests](../slide-deck/course_slides.md#slide-43), and the
[assignment](../assignments/W05_START_HERE.md). Target: at least 17/20 correct
tool selections, sourced issue facts and zero unauthorized reads/writes.

**Instructor grading starts with the [Week 5 submission](reports/submission-for-week5/README.md).**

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
| [auth.py](auth.py) | Local project grants for the standalone evaluation runner |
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
3. `jira/agent.py:analyze` starts `sdk_execute`, which configures the tools
   and calls the SDK runner. The model requests a tool or returns a decision.
4. `jira/tools.py:RequestContext` exposes the project, sprint, issue detail,
   dependency check and CSV preview tools. Each method reads
   Jira through `jira/client.py`; `jira/analysis.py` calculates flags and counts.
   Shared `_read`/`_save` helpers enforce scope, limits, authorization and tracing.
5. The tool stores evidence in `context.evidence` and returns the same evidence
   to the model. The runner repeats until a final decision or a limit/error.
6. `jira/agent.py:render` validates the model's evidence references, returns its
   answer for answerable questions and supplies fixed messages for other decisions.

`jira/runtime.py` handles model-call budgets and cost accounting. It supports the
conversation but can be skipped when first reading the main flow. Tool-name
dispatch via `context.invoke` is only an evaluation adapter; the SDK binds the
named methods directly. `models.py` defines the input/output shapes.

## Setup and run

Run from the repository root. Use an existing virtual environment or create a
fresh one. Week 5's dependency file does not install other weeks' stacks.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
pip install -r week5/requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Start the two lab services in separate terminals:

```powershell
uvicorn app.mock_jira:app --port 8001
uvicorn week5.api:app --reload --port 8006
```

Open http://127.0.0.1:8006/jira/, pick a project and dataset, and turn on
**Authorize** to run a question. The switch starts off so you can demo the API denial by
sending a question in that state. Activity appears as Jira tools run. Expand
it to see tool names and inputs. The API docs are at http://127.0.0.1:8006/docs.
Open **Traces** in the header to browse recent `tools.jsonl` runs for a project.
The page shows the saved question and provider cost estimate for each run where available.
New dependency checks show each Jira read, its outcome and how long it took.

- **Starter Jira** uses the original [30 issues](../data/jira/issues.json).
- **Workflow practice** uses [22 synthetic issues](../data/jira/workflow_issues.json) with
  conditional reads and dependencies. Try ALPHA with “is ALPHA-1201 still waiting on the signing fix or are we past that?”
  The default analysis date for this dataset is December 15, 2026, to match its golden answers.
- **1,000 issues** uses [a synthetic ALPHA sprint 12](../data/jira/issues_1000.json) for the dependency and export demos.

Chat answers follow the question asked. Expand **View JSON** to see the model
decision and the Jira evidence with the fields returned by each tool and computed flags.

**Demo cases** sends sample questions through the same model and tool flow as
typed questions. The model can refuse a cross-project question directly. If
it tries to read outside the selected project, the backend denies the read.
The write example uses the same read-only agent. In the timeout example, the
model still chooses the tool, and the Jira transport simulates timeouts so the
activity can show the real retries. Demo questions use the configured model
and count toward provider usage.

- **Partial result** selects ALPHA and the large dataset. One of three dependencies times out and the other two return statuses.
- **Successful retry** makes the first Jira read time out. The activity shows the retry and the answer arrives in the same chat turn.
- **Jira rate limit** returns a simulated `429` on the first read with `Retry-After: 1`. The client waits one second, then retries the same Jira request.
- **Full details for 1,000 issues** asks for all issue details without mentioning CSV. The agent explains the chat limit and offers **Download CSV** for all 1,000 alongside five preview rows.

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

Example request body for `POST /analyze-jira`

```json
{"project_id":"ALPHA","dataset":"workflow","authorized":true,"question":"Analyze sprint 12 blockers and overdue work","as_of":"2026-12-15"}
```

`dataset` accepts `starter` (the default) or `workflow`. `as_of` accepts an ISO date.
Omitting it uses the current UTC date for `starter` and `2026-12-15` for `workflow`.
Restart the mock Jira service after editing a fixture so it reloads the file.
The response contains project/date/status, the chat `answer`, the structured
model `decision` and the matching Jira `evidence` with Python-calculated flags.

The browser uses GET /jira-projects for the mock Jira project choices and
POST /analyze-jira/stream for newline-delimited JSON. The stream emits tool
start and finish events for authorized reads, followed by the same analysis
response or a safe error. Both analysis routes require `authorized: true`
and scope reads to the chosen project.

answered, refused, needs_input differ from failures: 403 denied access,
404 missing Jira record, 502 unusable upstream evidence,
503 disabled/budget/configuration/backend failure. Jira access is read-only.

## Checks and evaluation

```powershell
python -B -m pytest -q -p no:cacheprovider week5/tests tests/test_mock_jira.py
python scripts/smoke_test.py
python -m week5.evaluation.run
python -m week5.evaluation.run --mock --output week5/runs/canonical-mock
python -m week5.evaluation.run --mock --suite supplemental --output week5/runs/supplemental-mock
python -m week5.evaluation.run --mock --suite workflow
```

tiktoken may download encoding data on first use; later use is cached.
No model calls occur in these checks. SDK checks use fake models/local HTTP;
they skip if the SDK is absent. Default evaluation only prints a plan.
Mock mode uses the actual in-process Jira mock. The canonical and supplemental
suites use a scripted selector. `--suite workflow --mock` runs the fixed-routing
baseline against [19 golden cases](../data/evaluation/my_agent_cases.json). It
can follow one explicit active dependency. The multi-hop and shared-cause cases
show where that baseline runs out of rules. Keep the default date when comparing
against the golden answers. The scores measure observed calls, outcomes, and
returned evidence references. The report includes answer criteria for human review.

Real evaluation requires separately approved spending, --execute,
--allow-provider, positive --max-requests, --max-input-tokens,
--max-output-tokens, and the environment opt-in. CLI budgets cover the entire suite.
Each case also has a ceiling of eight model turns, 100000 input tokens, and 8192
output tokens. Run the same `--suite workflow` with `--execute --allow-provider`
and approved budgets to compare provider behavior with the fixed-routing baseline.
Create local grants for authorized canonical actors linh/ALPHA, minh/BETA and
hoa/GAMMA with `python -m week5.auth create --user linh --project ALPHA` and
the corresponding commands for Minh and Hoa. The runner checks those grants in
the local registry. Leave week5-denied-reader without access. Denied cases remain
in the fixed 20-case denominator even if blocked before a model call.

Every run creates a new folder under `week5/runs/` unless `--output` specifies one.
Open `README.md` for the scorecard and `artifacts/report.md` for questions,
expected answers, observed tool paths, and actual replies. The `artifacts/`
folder also contains fixture hashes, case JSON, tool traces, and usage/cost logs.
Canonical, supplemental and workflow suites each have their own denominator.
Historical integrated reports describe the retired architecture only.
