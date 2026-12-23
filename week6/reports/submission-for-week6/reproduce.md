# Reproduce the Week 6 evidence

Run these commands from the repository root with Week 6 dependencies installed. Configure the indexed Week 6 PostgreSQL database and paid model using the [application README](../../README.md). Keep both local services bound to loopback.

In the first terminal, start the original kit Jira service.

~~~powershell
python -B -m uvicorn app.mock_jira:app --host 127.0.0.1 --port 8001
~~~

In a second terminal, run the kit retrieval evaluation and the workflow evaluation. The workflow runner writes case JSON, API status sequences, evidence, review history, and application traces to a fresh directory. It creates synthetic reports and local send receipts in the configured Week 6 database. The invalid-citation scenario makes a real model call before injecting one unsupported reference. The timeout scenarios inject faults at the Jira transport and PostgreSQL query boundaries.

~~~powershell
python -B -m week6.evaluation.run
python -B -m week6.evaluation.workflow --output week6/runs/reproduce-workflow
python -B -m pytest -q -p no:cacheprovider week6/tests
~~~

For pytest, configure a disposable PostgreSQL database named `week6_test` via `WEEK6_TEST_DATABASE_URL`. Tests supply controlled model and retrieval responses. The paid evaluation uses your indexed database and configured model. Use `--case 7` with a fresh output directory to reproduce only the revision workflow.

## Runnable demo

Start the reporting app with the same Jira origin.

~~~powershell
python -B -m uvicorn week6.api:app --host 127.0.0.1 --port 8007
~~~

1. Open [Weekly reports](http://127.0.0.1:8007/). Set the demo identity to **ALPHA member**, enable **Authorize**, and generate sprint 12.
2. Confirm 10 issues, 2 done, 2 blocked and 8 overdue. Open a Jira citation, a project-document citation, and **Activity and review history**. Submit the draft.
3. Switch to **ALPHA PM** and open the latest report. Edit a proposed action, save, and submit the new revision. Approve the revision and click **Simulate send**. The receipt and audit history stay with the report.

The demo uses synthetic Jira data and a local receipt. The actor selector represents training roles.

The workflow input cases and expected values are stored in `data/evaluation/week6_workflow_cases.json`. Documents load directly from the kit's `data/documents/manifest.json`. Earlier captures retain the hashes of the equivalent document JSON used at capture time. New captures hash the manifest, source documents, workflow case file and Jira fixture.
