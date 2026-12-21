# Week 6 Â· Weekly reporting and PM review

Generate a project-scoped sprint snapshot, inspect the cited Jira issues and approved notes, edit risks and proposed actions, then approve or reject the exact revision. Delivery creates a local receipt. All Jira requests are read-only.

## Start locally

Run from the repository root with Python 3.11+ and the virtual environment activated. Install with `python -m pip install -r week6/requirements.txt`. The original kit Jira mock serves the 30 starter issues.

Set `WEEK6_DATABASE_URL` in the repository-root `.env` to your pgvector-enabled database. For a fresh database, initialize the schema, seed the kit documents, and create embeddings. For an existing indexed database, start the services directly.

~~~powershell
docker compose up -d db
python -m week6.setup init
python -m week6.setup seed
python -m week6.setup index
~~~

The setup role needs schema creation rights and permission to enable vector when installed. Repeating seed preserves unchanged chunk IDs and existing demo users.

Start these commands in separate terminals.

~~~powershell
python -B -m uvicorn app.mock_jira:app --port 8001
python -B -m uvicorn week6.api:app --port 8007
~~~

Open [Weekly reports](http://127.0.0.1:8007/) or [API docs](http://127.0.0.1:8007/docs). **Authorize** is a local training switch. It sends the selected demo identity in the `X-Demo-User` header. Keep the demo bound to localhost.

## Demo

1. Select **ALPHA member** and turn on **Authorize**. Generate ALPHA sprint 12. The Jira snapshot is fixed at 15 December 2026. Expect 10 issues, 2 done, 2 blocked and 8 overdue. Open ALPHA-103 and a cited project document. Inspect the blocker notes and activity.
2. Submit for review. Switch to **ALPHA PM** and open the latest report. Edit a proposed action, keep its citations, save and submit the new revision. Reject with a reason to request changes or approve to enable **Simulate send**.
3. Editing an approved report requires approval again. After sending, the saved receipt and history remain visible. Use beta-pm or gamma-pm for the other projects.

~~~mermaid
flowchart LR
    A[Check project access] --> B[Read Jira and dependencies]
    B --> C[Search approved notes]
    C --> D[Validate and save draft]
    D --> E[Awaiting review]
    E --> F[Approved]
    F --> G[Simulated receipt]
    E --> H[Rejected]
    H -->|Edit| D
    F -->|Edit| D
    D -->|Missing source| I[Partial draft]
    I -->|Regenerate| A
~~~

## Entry points

| Location | Responsibility |
| --- | --- |
| api.py, web/ | FastAPI routes and browser workspace |
| auth.py, db.py, schema.sql, setup.py | Project roles, transactions, schema and local setup |
| documents/ | Exact chunk versions and pgvector search |
| jira/ | Bounded GETs, issue validation, blocker dependencies and flags |
| reporting/workflow.py | Ordered generation steps, warnings, timings and failures |
| reporting/draft.py, models.py | Verified facts, narrative checks and response contracts |
| reporting/store.py | Immutable versions, row locks, review audit and receipts |
| provider.py, settings.py | Explicit model opt-in and per-run limits |
| evaluation/run.py | Live retrieval evaluation against the kit's gold labels |

Input documents come directly from `data/documents/manifest.json` and its original source files. Jira uses `data/jira/issues.json`. The self-written workflow cases and expected values live in `data/evaluation/week6_workflow_cases.json`. The workflow runner remains in `week6/evaluation/workflow.py`. Captured execution results are stored under `week6/reports/`.

## Report date

The app generates reports as of the current local date of the backend server. The UI shows “As of — today” and refreshes the date every minute, on window focus, and before generation. The API sets the date itself, including when a caller supplies an older date. Saved reports keep their original as-of date. Overdue means a non-Done issue with a due date strictly before the report date. Document indexing also uses the current date. Historical evaluation artifacts retain their recorded dates.

## Configuration and live mode

Week 6 reads the repository-root `.env`. Process environment variables take precedence. `WEEK6_DATABASE_URL` selects the app database, and `WEEK6_JIRA_URL` defaults to the local course mock. For tests, set `WEEK6_TEST_DATABASE_URL` to a disposable database named `week6_test`.

Supply `OPENAI_API_KEY`, set `WEEK6_ENABLE_MODEL_CALLS=1`, and set `WEEK6_MODEL` to a structured-output chat model. Set positive `WEEK6_MAX_REQUESTS`, `WEEK6_MAX_INPUT_TOKENS` and `WEEK6_MAX_OUTPUT_TOKENS`. Live is the default mode. Generation normally makes two requests, one query embedding and one drafting call. Run `python -m week6.setup index` after changes to approved documents. Embeddings use `text-embedding-3-small` with 1536 dimensions.

Review model-generated prose against source excerpts. Citation validation checks source IDs and protects computed facts. Model failure or invalid citations produce a failed run and a visible retry message. When one evidence source fails, a successful model call can still produce a partial draft with review blocked. The mock provides current statuses without completion timestamps.

## Verify

~~~powershell
python -B -m pytest -q -p no:cacheprovider week6/tests
python -B -m week6.evaluation.run
~~~

The runner uses the application index and the kit's `data/evaluation/retrieval_gold.json`. It reports Recall@5 across distinct document IDs and writes a dated JSON report. Use `--case RET-01` for a single paid query. These labels measure retrieval. The Week 6 tests cover report review and failure behavior with injected dependencies. See [submission evidence](reports/README.md).
