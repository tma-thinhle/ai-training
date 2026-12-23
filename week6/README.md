# Week 6 · Weekly reporting and PM review

Generate a project-scoped sprint snapshot in the background and inspect its Jira and document citations. Project members can edit the draft. The author submits it for PM review. Delivery creates a local receipt. All Jira requests are read-only.

[Week 6 submission](reports/submission-for-week6/README.md) · [Demo slides](presentation/index.html) · [Evaluation reports](reports/README.md)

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

Run `python -m week6.setup init` on existing databases to add the queue table. Start these commands in three separate terminals.

~~~powershell
python -B -m uvicorn app.mock_jira:app --port 8001
python -B -m uvicorn week6.api:app --port 8007
python -B -m week6.worker
~~~

Open [Weekly reports](http://127.0.0.1:8007/) or [API docs](http://127.0.0.1:8007/docs). **Authorize** is a local training switch. It sends the selected demo identity in the `X-Demo-User` header. Keep the demo bound to localhost.

## Demo

1. Select **ALPHA member**, enable **Authorize**, and generate sprint 12. The **Queue** shows requests across demo accounts. Open your report when its job is Ready. The server records the report date when it accepts the job.
2. Open **Edit draft** to update the report title, Risks, and Proposed actions. Progress, Done, Blockers, and Missing or uncertain information are read-only. Source evidence remains available beside the edited report.
3. Submit for review. Editing is locked until the PM requests changes. Switch to **ALPHA PM**, open the selected report from the persistent sidebar, and choose **Request changes**. Feedback is required.
4. Switch back to the member. Read the feedback attached to the reviewed revision, edit, save a new revision, and resubmit.
5. The PM approves the current revision and can **Simulate send**. Approved and sent reports remain locked. The sidebar shows title, creator, original creation time, state, revision and a short report ID.

To demo concurrent editing, open the same draft in two tabs using **ALPHA member** and **ALPHA PM**. Save a title change in one tab, then save an action change from the stale tab. Choose what to retain for each changed section and select **Save new revision**. Each successful save records a separate revision and editor. The author still owns submission.

The worker checks for jobs every second when idle and processes one job at a time. With the worker stopped, new jobs remain Queued. If a worker is terminated during a job, that job can remain Running. The demo uses a new request to retry and does not automatically replay interrupted jobs.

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
| reporting/jobs.py, worker.py | Persistent queue, job status and worker |
| provider.py, settings.py | Explicit model opt-in and per-run limits |
| evaluation/run.py | Live retrieval evaluation against the kit's gold labels |

Input documents come directly from `data/documents/manifest.json` and its original source files. Jira uses `data/jira/issues.json`. The self-written workflow cases and expected values live in `data/evaluation/week6_workflow_cases.json`. The workflow runner remains in `week6/evaluation/workflow.py`. Captured execution results are stored under `week6/reports/`.

## Report date

The API records the server's local date when it accepts a job. The worker uses that date, including when the queue spans midnight. Saved reports keep their original as-of date. Overdue means a non-Done issue with a due date strictly before the report date.

## Configuration and live mode

Week 6 reads the repository-root `.env`. Process environment variables take precedence. `WEEK6_DATABASE_URL` selects the app database, and `WEEK6_JIRA_URL` defaults to the local course mock. For tests, set `WEEK6_TEST_DATABASE_URL` to a disposable database named `week6_test`.

Supply `OPENAI_API_KEY`, set `WEEK6_ENABLE_MODEL_CALLS=1`, and set `WEEK6_MODEL` to a chat model that supports function calling and structured outputs. Start with `WEEK6_MAX_REQUESTS=7`, `WEEK6_MAX_INPUT_TOKENS=30000`, and `WEEK6_MAX_OUTPUT_TOKENS=4000` for the multi-query flow. The retrieval agent can run up to four model turns and two search batches, with at most six queries total. Each batch can use one embedding request. The draft uses a separate model call. See the [retrieval design](SPRINT_RETRIEVAL_DESIGN.md).

Existing embeddings are readable. Run `python -m week6.setup seed` and then `python -m week6.setup index` when ready to rebuild existing kit documents as section chunks with titles included in their embeddings. Index after changes to approved documents. Embeddings use `text-embedding-3-small` with 1536 dimensions.

Review model-generated prose against source excerpts. Citation validation checks source IDs and protects computed facts. Model failure or invalid citations stop draft generation and show a retry message. When one evidence source fails, a successful model call can still produce a partial draft with review blocked. The mock provides current statuses without completion timestamps.

## Verify

~~~powershell
python -B -m pytest -q -p no:cacheprovider week6/tests
python -B -m week6.evaluation.run
~~~

The runner uses the application index and the kit's `data/evaluation/retrieval_gold.json`. It reports Recall@5 across distinct document IDs and writes a dated JSON report. Use `--case RET-01` for a single paid query. These labels measure retrieval. The Week 6 tests cover report review and failure behavior with injected dependencies. See the [Week 6 submission](reports/submission-for-week6/README.md) for saved results and traces.
