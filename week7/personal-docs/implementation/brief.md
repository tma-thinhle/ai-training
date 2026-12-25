# Week 7 implementation brief

## What the first implementation should prove

- A teammate can start the integrated system from documented steps and run a report through Jira reads, document retrieval, the background worker, approval, and simulated send.
- Automated checks cover the API, retrieval, workflow, and safety behavior. A required check failure blocks staging deployment.
- A staging release can be tied to the version that passed checks. The README and pipeline describe how to repeat the deployment.
- Operators can follow a request into its background job and locate a failing step. Telemetry covers latency, token use, estimated spend, and tool traces with sensitive values excluded.
- Staging preserves project boundaries and the approval requirement. Verification covers denied access, safe handling of untrusted content, and attempted send without approval.

The [Week 7 Compose file](../../compose.local.yml) defines the separate runtime. Week 7 has its own Python package, schema, Jira mock, UI, and tests. Its shared inputs are the read-only synthetic fixtures in the starter kit's `data/` directory.

## Engineering standard

Use synthetic fixtures to exercise the configured code path. The Week 6 retrieval lesson applies directly here. A small corpus can keep checks affordable, and the report should still retrieve through the system's search path. Keep faithful boundaries around the worker, database, and authorization. A fake external service is useful when its boundary and the behavior it verifies are explicit.

Choose the smallest design that handles the operational problems we expect. For each consequential choice, state the expected behavior in a normal run and a failure, why it matters at our scale, and how we will verify it. Capture resource trade-offs such as hosting cost, additional services, and maintenance effort alongside the decision.

## Decisions to discuss

| Area | Behavior to settle | Status |
| --- | --- | --- |
| Staging and release | Where the app and worker run, who can access staging, what triggers a release, and how we restore service after a bad release. | Behavior agreed below. AWS is approved. Region, deployment target, and staging hostname are open. |
| Database and worker | How staging initializes the database and what happens to existing data and queued or running jobs during deployment. | Deployment behavior agreed below. First-time initialization remains open. |
| CI and evaluations | Which checks gate every change, and when to run checks that depend on live model calls or paid resources. | Agreed below. |
| Access and secrets | How staging identifies users, enforces project and approval checks, and supplies runtime secrets. | Behavior agreed below. Identity and secret providers are open. |
| Telemetry and incident response | What requesters and operators see, what triggers a notification, and how the app behaves during a telemetry outage. | Behavior agreed below. Destination and thresholds are open. |
| Capacity and spending | How staging handles bursts of work and limits model use. | Behavior agreed below. Numeric limits are open. |

## Agreed deployment behavior

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Release trigger | Run CI on every pull request. After a merge passes CI, a maintainer starts staging deployment through the pipeline. Deploy the exact build that passed the checks. | A failed build cannot be released. A successful staged version matches the approved build identifier. |
| Release verification | After deployment, run a synthetic report through the API, queue, worker, Jira, document retrieval, approval, and simulated send. Mark the release successful only after that flow passes. Use a dedicated synthetic project so release-check reports stay out of reviewers' working queues. Keep a separately runnable live-model check. | The flow succeeds in the synthetic project and its reports stay out of reviewer queues. A release with a working UI and broken worker fails verification. |
| Recovery | If startup or release verification fails, restore the previous known-good app version automatically when it is compatible with the current database schema. Verify the restored version. If rollback is unsafe or recovery fails, show that the release failed and needs intervention. | A compatible failure restores and verifies the previous version. An incompatible schema or failed recovery leaves a visible failure requiring intervention. |
| Concurrent releases | Allow one staging deployment at a time. Reject a second request while a deploy is in progress and identify the active release. | A second request is rejected without changing the running deployment. |

## Agreed worker and database behavior

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Queued reports | Keep queued jobs in the database. The replacement worker picks them up under the original report IDs. Users can still see their status and do not need to resubmit. | Queue a report, replace the worker, and confirm the same job completes under the same report ID. |
| Running reports | The old worker stops claiming jobs and has a bounded grace period to finish active work. An interrupted job is retried under the same report ID. After the retry limit, show a visible failure. Prevent duplicate drafts if attempts overlap. | Verify completion during the grace period, recovery after interruption, a single draft when attempts overlap, and a visible failure when retries run out. |
| Existing staging data | Preserve reports, approvals, and indexed documents during ordinary releases. Run a migration as an explicit release step only if the database schema changes. Resetting demo data is a separate action. | Deploy against seeded staging data and confirm those records persist. A release without a schema change skips migration. |

The exact grace period is open. Choose it after measuring normal report runtime.

## Agreed CI and evaluation behavior

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Required PR checks | Every PR must pass automated API, retrieval, report workflow, access, and approval checks before merge. Integration checks use real PostgreSQL with pgvector and the application worker. Use controlled model responses where workflow checks need repeatable output. | CI requires the checks to pass. Integration evidence shows retrieval through pgvector and report completion by the worker. |
| Live evaluation before staging | Require a passing live model evaluation for changes that affect AI behavior, including prompts, model settings, retrieval, and report assembly. Infrastructure-only changes can proceed with the required CI checks and staging verification. Keep live evaluation manually runnable for any release. | An AI behavior change cannot reach staging without a passing live evaluation. An infrastructure-only change can follow the normal release path. |
| Evaluation failures | An access or approval failure blocks the change regardless of aggregate score. Provider unavailability during a required live evaluation leaves the release blocked and allows a rerun. Retain the original outcome and distinguish a safety failure, a quality failure, and an unavailable provider. | A high score cannot override a safety failure. A provider outage cannot satisfy the gate, and the original result remains visible after a rerun. |

## Agreed staging access and secrets

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Staging access | Invite-only staging uses individual accounts with explicit project memberships and project-specific roles. Users can switch among their assigned projects. Only administrators can change role assignments. | An uninvited account cannot enter staging. A reviewer can access assigned projects and is denied access to other projects and role administration. |
| Report approval | A different person with the PM role in the report's project must approve the exact revision, even if the author is a PM. Editing an approved report requires fresh approval before simulated send. | Deny self-approval, including by a PM, and deny approval from a PM outside the project. Allow a different PM in the project to approve. Verify an edit prevents sending until the new revision is approved. |
| Release check access | The automated release check has separate requester and approver identities limited to the dedicated synthetic project. They use the same authorization and approval flow as reviewers. | Verify the release check can complete in its project and its identities are denied access to reviewers' projects. |
| Runtime secrets | Supply credentials at runtime and grant each service only the credentials it needs. Missing required credentials fail the affected service's readiness check with a safe message. If a credential is rejected during use, show a safe operation failure and notify the operator. Keep secret values out of logs, traces, alerts, and responses. | Start a service without a required credential and verify readiness fails. Use a rejected test credential and verify the operation fails and an operator notification is produced without exposing the value. |

## Agreed telemetry and incident response

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Requester visibility | Show queued, running, retrying, ready, and failed states. On failure, show the failed step when known, a safe explanation, and the report ID. Allow retry of a recoverable failure under the original report ID without duplicate work. | Exercise a recoverable failure and verify the visible state history, safe explanation, and a retry that keeps the same report ID. |
| Operator diagnostics | Look up a report ID to follow the API, queue, worker, Jira, retrieval, and model calls. Show the deployed version, queue wait, step durations, retries, tool outcomes, token use, and estimated spend. Exclude raw prompts, retrieved text, report contents, and credentials. | Look up a completed and a failed report, follow the steps across processes, and inspect the emitted records for the expected fields and redaction. |
| Notifications | Notify the operator on failed deployments, rejected required credentials, stalled queue progress, or recurring job failures. A single isolated job failure is visible to the requester and in operator diagnostics. | Trigger each notification condition and verify an isolated failure stays visible without sending a notification. |
| Telemetry outage | Continue normal report generation, review, and send when telemetry is unavailable and authoritative state can still be saved. Preserve report status and approval history in the database. Expose the gap in diagnostic data when telemetry returns. A send requires valid, persisted approval even during an outage. | Interrupt telemetry with the database available and verify a report completes with durable approval and a visible diagnostics gap. Verify that an unsaved approval cannot authorize send. |

## Agreed capacity and spending

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Capacity | Limit concurrent report jobs and accept waiting reports into a bounded queue. At capacity, tell the requester to try again later and create no job. | Saturate the worker and queue. Accepted jobs stay visible as queued, concurrency stays within its limit, and a rejected request creates no job. |
| Per-report model limits | Limit model requests and tokens per report across all attempts, including retries. Stop with a visible reason before a call that would exceed the limit. | Exhaust the allowance across attempts and verify no additional model call is made and the report shows the reason. |
| Shared daily spending limit | Enforce a configurable daily limit on estimated model spend. Account for the estimated maximum cost of in-flight calls before admitting a new billable call. At the limit, block new billable calls and show why. Keep existing reports readable and reviewable. | Run concurrent requests near the limit. Verify admission accounts for in-flight calls, over-limit calls are blocked, and existing reports still open and can be reviewed. |
| Live evaluation allowance | Give live evaluations their own allowance within the overall staging limit. A required evaluation that cannot run within its allowance keeps the release blocked. | Exhaust the evaluation allowance, verify reviewer capacity remains available within its allowance and the overall limit, and verify a required evaluation still blocks release. |

Choose the numeric limits after measuring a normal report and a live evaluation.

## Agreed hosting and recovery

| Decision | Expected behavior | Verification |
| --- | --- | --- |
| Staging environment | Use an approved hosted environment with a stable HTTPS URL. Start with one app instance and one worker. Brief downtime for maintenance or recovery is acceptable. | An invited reviewer can use staging independently of the developer's laptop. |
| Network access | Expose the app and API through the staging URL with invite-only access. Restrict direct access to the database, worker, and synthetic Jira to the services that need them. | Verify reviewer access through the staging URL and verify the internal services are inaccessible directly from outside the environment. |
| Fresh setup | Document how to initialize the database, load approved synthetic fixtures, and prepare the document index. Re-running setup preserves reports and approvals. Resetting demo data is a separate action. | Build a fresh environment and run setup a second time with existing reports and approvals. Verify they are preserved. |
| Host or database loss | Back up the database daily and store backups separately from the app host. Document and test recovery to a clean environment. Up to one day of staging data loss is acceptable. | Restore a daily backup into a clean environment and verify reports, approvals, and document data are usable. |

## Implementation progress

- The [local runtime](../../README.md#local-baseline) provides invited accounts, project-scoped job listings, independent PM approval, and dedicated release identities. The synthetic release check passed over HTTP with separate API, worker, and Jira processes and a local pgvector database. It read Jira and indexed sections and saved a receipt after peer approval.
- The worker drains on shutdown and reclaims expired jobs with the same ID and a bounded attempt count. Publication verifies the current claim in the report transaction. Recoverable failures can be retried from the account-mode queue under the same ID. Overlapping attempts and failed telemetry writes have database-backed checks.
- Queue capacity, model reservations, isolated evaluation allowance, diagnostics gap markers, and local notification transitions are implemented. Spending numbers and alert thresholds remain subject to measurement. Local tests use synthetic credentials and controlled model results.
- The [local release controller](../../README.md#local-release-controller) validates the candidate image and live evaluation status, serializes releases, and exercises rollback decisions. The [GitHub Actions template](../../ci/week7-checks.yml) defines the pgvector job and is kept with the rest of Week 7. Hosted CI registration remains open. A schema change defaults to operator recovery when compatibility is unproven.
- Docker Engine and Compose run inside Ubuntu WSL. A fresh Compose build passed readiness and the synthetic release check through the containerized API, worker, Jira mock, and pgvector database.
- Both failure rehearsals passed on a separate Compose project with its own database. Killing the worker after it claimed a report led to one saved draft under the original ID on attempt two. The rehearsal used a 12-second job lease to keep the test short. A same-schema image with the Jira release fixture disabled passed readiness but failed the synthetic report check. The release controller recorded `rolled-back`, restored the previous image, and verified it with another synthetic report. The test images and release records were local, and no paid evaluation ran.
- The [database recovery drill](../../README.md#database-recovery-drill) restored a sent report, its revision and reviewer approval, and two indexed chunks to a fresh database. Daily scheduling, an off-host destination, hosted HTTPS, alert delivery, and deployment infrastructure are deferred to the AWS phase. No AWS resources were created and no paid model evaluation was triggered during local verification.
- After separation, all 53 tests under `week7/tests` passed against the disposable `week7_test` pgvector database. The HTTP release check also passed with the separate `week7.api`, `week7.mock_jira`, and `week7.worker` processes. The repository-wide suite previously stopped during Week 5 collection because those fixtures import `issue_summary` from the starter Jira mock, which did not export it at the start of Week 7.
