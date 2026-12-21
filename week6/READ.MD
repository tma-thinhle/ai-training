where do youstore the 10cases and the 3 error ingestion
The 10 cases, including the 3 failure scenarios, are defined in [data/evaluation/week6_workflow_cases.json](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/data/evaluation/week6_workflow_cases.json).

The failure injection code lives in [week6/evaluation/workflow.py](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/evaluation/workflow.py):

- Case 8 — Jira timeout: jira_timeout() makes Jira requests time out.
- Case 9 — Document timeout: document_timeout() forces a PostgreSQL query timeout.
- Case 10 — Invalid citation: InvalidCitation inserts a nonexistent source reference into a paid model response.
  Their results and traces are linked from the [submission case review](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-review.md).

Walk me through the 10 cases, especially the 3 error injections. What does each case test, what should happen, and how do we decide if it passes?
Worked for 24s
The ten cases test two things together: whether we generate a useful draft from the available evidence, and whether the application enforces the review process correctly.

Their inputs and expected values are in [week6_workflow_cases.json](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/data/evaluation/week6_workflow_cases.json). The runner performs the requests and checks the results in [workflow.py](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/evaluation/workflow.py).

While reading the current runner, I found regressions introduced during the recent case-file extraction. I’ll explain the intended tests first, then identify those issues explicitly. The saved submission results describe earlier executions.

How a case receives a pass

The runner calls our application’s API, captures the report and trace, and executes assertions such as:
assert report["complete"] is False
assert response.status_code == 409
A failed assertion marks the case as failed. There is no model acting as a judge. These are automatic checks of specific facts and behaviors. A human still needs to review whether the model’s prose makes sense.

For successful generation, the common checks include a response within two minutes, a live model response with recorded output usage, project-scoped evidence, valid citation references, and an initial draft state without a send receipt.

Case 1 — Can a normal report reach approved delivery?

We generate an ALPHA Sprint 12 report using Jira and project documents.

The expected summary is 10 issues, 2 done, 2 blocked, and 8 overdue. We also expect the report to contain document evidence and the trace to show successful Jira retrieval, document retrieval, analysis, and drafting.

Then we exercise the business process:

1. Try sending immediately. The server must refuse.
2. Submit the draft as an ALPHA member.
3. Approve it as the ALPHA PM.
4. Send it.
   It passes when the facts and steps match, the premature send is denied, and the approved send creates a receipt for revision 1. This tests the main usable path through the product. [Case 1 evidence](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-01.json)

Case 2 — Are the individual ALPHA facts preserved?

Case 1 checks the totals. Case 2 checks selected records behind those totals:

- There are ten sprint issue references.
- ALPHA-103 is blocked.
- ALPHA-107 has the blocker note “Awaiting API contract.”
- ALPHA-101 is Done.
  It passes when those returned facts match the expected values. This helps catch a report that has plausible totals but uses the wrong issues or changes their details.

These expectations belong in the case data. They are values we know independently from the kit fixture. [Expected ALPHA facts](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/data/evaluation/week6_workflow_cases.json)

Case 3 — Does the same process work for BETA?

We generate BETA Sprint 12.

We expect the same aggregate counts in this synthetic fixture, plus BETA-101 being Done and BETA-106 having blocked=false. All evidence must belong to BETA.

It passes when the BETA facts and project scope match. This checks that the workflow works beyond the default ALPHA project.

Case 4 — Does GAMMA preserve project and ownership facts?

We generate GAMMA Sprint 12.

We expect the aggregate counts, GAMMA-103 being blocked, and GAMMA-107 being assigned to Binh. All evidence must belong to GAMMA.

It passes when those facts match. Cases 2–4 are selected factual checks. They do not automatically verify every sentence in the generated report.

Case 5 — Can we distinguish an empty sprint from a broken Jira service?

We request ALPHA Sprint 99, which has no issues.

Jira should successfully return an empty list. The application should produce a report saying no issues were returned, with no invented Jira references or blockers.

That report can still contain project context from documents. In the saved run, the model proposed an action related to the project’s documented identity-service risk.

It passes when the report explicitly represents an empty sprint and invents no sprint issues or blockers. Empty data is a successful read with zero results. [Empty-sprint result](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-05.json)

Case 6 — Are project access and PM permissions enforced by the server?

We create an ALPHA report, then try operations using different identities:
Attempt Expected result
BETA PM generates an ALPHA report Denied
BETA PM opens the ALPHA report or its trace Unavailable
BETA PM sends the ALPHA report Unavailable
ALPHA member submits the report Allowed
ALPHA member approves or rejects it Denied
ALPHA PM sends it before approval Denied
It passes only when all those responses match.

The runner sends HTTP requests directly, so this tests backend enforcement even if someone bypasses the interface buttons. [Role-check requests and responses](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-06.json)

Case 7 — Does approval apply to the exact content reviewed?

This case follows several revisions:
Revision 1 → submit → reject
Revision 2 → edit → submit → approve
Revision 3 → edit again → approval required again
After revision 3 exists, the runner attempts two sends:

- A request naming revision 2 must fail because it is stale.
- A request naming revision 3 must fail because revision 3 lacks approval.
  It then submits and approves revision 3. Sending succeeds. Repeating that send must return the same receipt.

It passes when the revisions and states change correctly, both unsafe sends are denied, and retrying the successful send produces no duplicate receipt.

This is the test behind the question “What prevents an old approval from authorizing newly edited content?” The answer is the revision and state checks in store.change(). [Implementation (line 78)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reporting/store.py:78) · [Saved lifecycle](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-07.json)

Case 8 — Inject a Jira timeout

We replace the Jira HTTP transport with a function that raises a timeout whenever the client makes a request:
def jira_timeout(request):
raise httpx.ReadTimeout("Injected Jira timeout")
This lets us exercise the application’s retry behavior reliably. We do not need to wait for a real network outage.

The expected sequence is:
Jira attempt 1 → timeout
Jira attempt 2 → timeout
Jira attempt 3 → timeout
Documents → available
Model → drafts using document evidence
Report → partial
Submit/send → denied
It passes when the trace contains exactly retry, retry, failed for the sprint read, document evidence remains available, the report is incomplete, and submission and sending both return 409.

The behavior under test is bounded recovery followed by an honest partial result. The retry loop lives in the Jira client. The completeness decision and approval restriction are separate application controls. [Injection (line 23)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/evaluation/workflow.py:23) · [Jira retries (line 46)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/jira/client.py:46) · [Case 8 trace](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-08.json)

Case 9 — Inject a document-query timeout

Here Jira works normally. We replace document retrieval with a function that opens a PostgreSQL connection and executes:
SET LOCAL statement_timeout = 5;
SELECT pg_sleep(0.1);
The first statement gives that transaction’s queries a 5-millisecond limit. The second tries to sleep for 100 milliseconds, so PostgreSQL cancels it. The connection context rolls back the failed transaction.

This produces a real database timeout through a controlled query. It leaves the document corpus and embeddings untouched.

The expected sequence is:
Jira → available
Document query → canceled
Model → drafts using Jira evidence
Report → partial, with missing-document warning
Submit/send → denied
It passes when the document step is marked failed, Jira evidence remains, generation returns a partial draft, and submission and sending return 409.

This was the case affected by our prompt mismatch. The successful rerun cited Jira for risks and actions while the application reported the missing documents separately. [Injection (line 27)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/evaluation/workflow.py:27) · [Successful case 9 rerun](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/document-timeout-prompt-fix/case-09.json)

Case 10 — Inject an invalid citation into the model response

Both evidence sources work, and we make a real paid drafting call. After the model responds, the test replaces its actions with one containing this reference:
{
"text": "Review readiness.",
"kind": "proposal",
"refs": ["doc:invalid"]
}
There is no doc:invalid in the evidence map.

The application should reject the narrative, return 503, save a failed trace, and create no report.

It passes when all those conditions hold, including a database check that no report exists for that run.

This tests whether application validation can stop unsupported model output. Because we deliberately insert the bad citation, it does not measure how frequently the model invents citations naturally. [Injection (line 33)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/evaluation/workflow.py:33) · [Citation validation (line 90)](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reporting/draft.py:90) · [Case 10 evidence](C:/Users/Ha Bui/Desktop/Task Manager App/ai-training/week6/reports/submission-for-week6/starter-artifacts/case-10.json)

There are several issues in the current runner that I found while preparing this explanation. The recent extraction into JSON left the selected issue-field expectations unread, so cases 2–4 currently lack some of their intended factual checks. Cases 3 and 4 also fall into the partial-failure branch incorrectly. Case 1 still contains a duplicate hardcoded summary with corrupted characters. Finally, case 10’s JSON has an unused complete: true field even though the expected result creates no report.

Those are evaluation-code defects. The saved 10/10 evidence combines executions captured before that extraction with the later case 9 rerun. It should not be taken as proof that the current runner can reproduce all ten passes today.
