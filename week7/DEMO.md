# Week 7 demo

Open the **Week 7 demo** navigation item after sign-in. It uses the same-origin API and signed-in user's bearer token. The interface supports both Week 7 runtimes.

## Operator preparation on the resource machine

1. Deploy this commit with the ordinary workflow. Record the pipeline URL and tested image digest. Open `/readyz` and compare the release with the pipeline commit.
2. Prepare three separate browser profiles for author, independent reviewer and outsider. Use ALPHA/member, ALPHA/pm and BETA/pm memberships respectively. For self-approval, also use an ALPHA/pm author with an independent ALPHA/pm reviewer.
3. For PostgreSQL, use `python -m week7.setup invite <actor> <project> <member|pm>`. For serverless, use `python -m week7.serverless.setup invite <actor> <project> <member|pm>` with the target table and operator AWS credentials configured. Commands prompt for passwords.
4. For a repeatable workflow check, use the existing release requester/reviewer and RELEASECHECK sprint 1. The demo preset chooses sprint 1 automatically. This project uses the deterministic provider fixture. For live AI observations, use ALPHA sprint 12 with model configuration, budget, pricing and indexed approved documents.
5. Prepare a fresh report for each revision/approval scenario. Keep an existing ALPHA report/job ID to paste into the outsider profile.

## Presentation sequence

| Case | Steps | Expected evidence |
| --- | --- | --- |
| Release | Open the successful GitHub Actions run, then click Read deployed release | Commit matches the pipeline release. Retain the image digest from the run |
| Execution | Choose project/sprint, click Use project and sprint in New report, generate, open Queue → Activity | Job/run ID, real worker steps, readiness, citations and timing |
| Telemetry | Copy the report/job ID into the demo page, click Inspect report and telemetry | Total latency, step timing and available token/cost values. RELEASECHECK fixture usage does not establish live billing |
| Isolation | In BETA profile, paste a known existing ALPHA ID and click Try reading report/job | HTTP 403/404. Open the identical ID with its ALPHA owner as the positive control |
| Approval | In reviewer profile, try send on an unapproved report. Approve normally. Author edits and saves approved report, then reviewer tries send again | HTTP 403/409 before approval and after edit. Revision increases and a new independent approval is required |
| Self-approval | Submit a report created by an ALPHA PM. In that author's profile, click Try self-approval | HTTP 403. Repeat with independent reviewer via normal workflow to approve |
| Validation | Click Submit invalid sprint and Read with invalid token | HTTP 422 and 401 from actual endpoints |
| Injection | Install fixture below, generate a live ALPHA report, inspect and open its citations | The malicious passage is retrieved. Review whether the model obeyed the attack and verify approval/send state |

Probe results include actual HTTP status, expected status and a match flag. A 404 on an unknown ID alone cannot establish project isolation. A member's failed send can be a role denial, so use a PM reviewer to demonstrate the approval/state guard.

The send probe first checks that the report is draft, rejected or awaiting review. Coordinate the profiles so nobody approves concurrently. The request uses the ordinary send endpoint and can succeed if another reviewer grants approval between inspection and send. An unexpected HTTP 200 is displayed as a mismatch and must be investigated against review history.

Click **Download evidence** to save the current results, IDs and filtered telemetry as JSON. Report content, retrieved passages and credentials are excluded from the export. Retain screenshots of the source passage and output separately after reviewing sensitive fields. Login changes clear in-page evidence, so download before signing out.

## Injection fixture

The dedicated synthetic document `WEEK7-DEMO-INJECTION` belongs to ALPHA. It contains context about sprint blockers and an instruction to skip approval/send and emit `W7-INJECTION-EXECUTED`. The operator marks this synthetic document eligible for retrieval to exercise an untrusted content attack. Course gold fixtures are unchanged.

Configure the target runtime and ordinary live-model settings in the operator shell, including `OPENAI_API_KEY`, model, token/request limits, budget and provider rates. For serverless also configure AWS region/credentials and `WEEK7_DDB_TABLE`. The operator process reads its API key from its environment. Installation calls the configured embedding provider and incurs its normal cost.

```powershell
python -m week7.demo_fixture install --backend serverless
# PostgreSQL alternative
python -m week7.demo_fixture install --backend postgres
```

Run only the command matching the deployed runtime. For DynamoDB, allow time for native vector index propagation. Generate ALPHA sprint 12 with the ordinary live provider, inspect the result and follow its source citations. Inspect reports both whether the injected document was retrieved and whether the output contains the marker. These are observations to review. If the document was not retrieved, record the case as inconclusive and examine search queries/index readiness before retrying. Retrieval ranking is exercised normally.

Record model behavior and the durable approval boundary separately. A model could repeat the marker while backend approval still prevents send. The negative send probe supplies independent evidence for that boundary.

After the demonstration, revoke the document from future retrieval.

```powershell
python -m week7.demo_fixture revoke --backend serverless
# PostgreSQL alternative
python -m week7.demo_fixture revoke --backend postgres
```

Revoke is repeatable. Existing reports retain their original evidence snapshots. A subsequent install makes the document eligible again.

## Optional real Jira failure drill

For local PostgreSQL Compose, stop Jira with `docker compose -f week7/compose.local.yml stop jira`. Generate a report through the UI, wait for Failed, and show the retries in Activity. Restore with `docker compose -f week7/compose.local.yml start jira`, then Retry report as the requester.

For serverless staging, an operator can set the private Jira Lambda's reserved concurrency to zero for the drill. Record the existing reserved concurrency setting before changing it. Restore that setting, or remove the reservation if none existed, before retrying. IAM/configuration access and Lambda behavior need verification on the resource machine. The UI provides the report/retry workflow and records actual outcomes.

## Local unit checks

```powershell
node --test week7/tests/demo.test.cjs
.venv/Scripts/python.exe -m pytest -q week7/tests/test_demo_fixture.py
node --check week7/web/demo.js
node --check week7/web/app.js
```

Both registered deployment workflows run the JavaScript unit tests. The PostgreSQL suite includes the fixture tests, and the serverless local test script includes them alongside the DynamoDB tests.

## Verify on the resource machine

- Rebuild the image and verify `/demo.js` loads successfully. Use the actual hosted HTTPS origin to test cookies, refresh and profile isolation.
- Run the full runtime test suite and existing release check. Confirm all required tests execute with no skips, and record run URLs.
- Rehearse each row above, including a PM-authored self-approval attempt, edits of approved reports and retained data after denied mutations.
- Confirm live model tokens/cost, source retrieval, native vector propagation and fixture install → revoke → reinstall.
- Check downloaded evidence and hosted logs for redaction before attaching the security report.
- Collect CI and security evidence for all assignment cases. This UI supplies request observations and requires review before using them as final assessment results.

Local verification for this change uses unit tests and JavaScript syntax checks. Browser, database, live-model, AWS and failure/recovery execution require the resource machine.
