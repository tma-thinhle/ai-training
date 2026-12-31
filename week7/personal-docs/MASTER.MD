# Week 7 study and implementation index

Read this page first when resuming Week 7. It records the current state and points to the detailed notes. The [course slides](../../slide-deck/course_slides.md#slide-34) define the assignment. These notes record how we are approaching it.

## Where we are

- We covered the Week 7 deliverables and what a staging deployment should look like. See the [release overview](learning/release-overview.md).
- The learner said DevOps and CI/CD are new to them. We can explain concepts as they come up in design discussions or the implementation walkthrough.
- We agreed on [deployment](implementation/brief.md#agreed-deployment-behavior), [worker and database](implementation/brief.md#agreed-worker-and-database-behavior), [CI and evaluation](implementation/brief.md#agreed-ci-and-evaluation-behavior), [staging access and secrets](implementation/brief.md#agreed-staging-access-and-secrets), [telemetry and incident response](implementation/brief.md#agreed-telemetry-and-incident-response), [capacity and spending](implementation/brief.md#agreed-capacity-and-spending), and [hosting and recovery](implementation/brief.md#agreed-hosting-and-recovery).
- AWS is the approved cloud platform. The learner asked to implement and test locally before creating or applying cloud resources. The AWS region, deployment target, and staging hostname are open.
- Week 7 owns its application, Jira mock, worker, web UI, tests, database schema, and release tooling. We copied the Week 6 baseline into Week 7 and restored earlier application files after the split. Shared starter fixtures are read in place.
- The [local runtime](../README.md#local-baseline) has been exercised over HTTP with separate API, Jira, and worker processes and a disposable WSL pgvector database. See the [implementation progress](implementation/brief.md#implementation-progress) for what was verified and what remains.

## Follow-up work from the design discussion

Week 7 now uses invited app accounts with short-lived bearer tokens and rotating refresh cookies. The browser no longer exposes the demo authorization switch. Hosted account administration and session behavior are in the [staging runbook](../staging/README.md#app-accounts-and-sessions). GitHub-to-AWS OIDC remains separate from app sign-in.

Local authentication verification on 2026-12-29 passed 61 tests with PostgreSQL and pgvector, including access expiry, refresh rotation and replay, logout, password-change revocation, and login throttling. The Docker failure rehearsals completed using bearer authentication. Hosted HTTPS and browser cookie behavior on AWS remain to be verified during the first staging deploy.

The learner selected the two demos below for Week 7. Update their design and acceptance criteria as we discuss them. Implementation starts after the learner delegates the work.

### Demo 1 · Detect and recover a stalled report queue

**Question.** How does an operator find out that report generation is stuck while the website and API still respond, and how do they confirm recovery?

**Current baseline.** Local tests and rehearsals cover worker restart and job reclaim. The operations monitor detects a stalled queue and emits active and resolved notifications to the terminal. Hosted alert delivery is still open. See the [implementation progress](implementation/brief.md#implementation-progress) and [operations monitor](../operations.py).

**Proposed staging demo**

1. Stop the worker while the web app and API stay available. Generate a report and record its job ID. The job stays **Queued**.
2. After the configured stall threshold, an operator receives a queue-stalled alert in the chosen channel. They use the queued job ID to confirm that the report has made no progress.
3. Restart the worker. The original job reaches **Ready** and produces one draft without the requester submitting again.
4. Confirm the operator receives a **Resolved** notification after the queue resumes progress.

**Open decisions.** Choose the alert destination, how the operator finds the affected job from the alert, and the stall threshold for staging and the demo. Hosted staging is already part of the Week 7 assignment.

### Demo 2 · Recover after a failed database migration release

**Question.** How does an operator restore service when a release fails after changing the database structure?

**Current baseline.** Week 7 already rehearsed app rollback with an unchanged database structure and separately restored a backup into a fresh database. The controller stops further deployments and requires operator intervention when a failed release changes the schema and compatibility is unproven.

**Proposed demo**

1. Use a disposable database with an existing approved report and a queued job. Apply a small migration, then deliberately fail the release check.
2. Show the controller stop and signal that an operator needs to intervene. Inspect the resulting schema and verify the existing approval data.
3. If the previous app is incompatible with the new schema and the approval data is intact, deploy a corrected version against the migrated database. This is the roll-forward path. A compatible previous version would allow app rollback.
4. Verify that the existing approval is readable and the original queued report completes. Record the decision and verification steps in a short recovery runbook.

**Open decision.** Pick the schema change and the failure to inject. If the migration rewrites existing data, compare the affected records against the original data to verify that the migration preserved them.

### Additional research for discussion

- **Exercise hosted CI/CD from a clean runner.** The local controller has passed release and rollback rehearsals. The workflow under `week7/ci/` remains a template. The assignment baseline should show a clean hosted runner building a container, retaining its registry digest, deploying that same artifact to HTTPS staging, and running the existing end-to-end release check against that URL. See [Google SRE guidance on release engineering](https://sre.google/sre-book/release-engineering/).
- **Separate database permissions for runtime and migrations.** Local Compose gives setup, API, and worker the same PostgreSQL credentials. On staging, use a schema owner or migration identity for schema changes and a runtime identity with only the access the API and worker need. Verify that report generation and approval work under the runtime identity and that PostgreSQL denies a schema change attempted with it in a disposable database. See [local Compose](../compose.local.yml) and [PostgreSQL privileges](https://www.postgresql.org/docs/current/ddl-priv.html).
- **Restore the whole staging service after host or database loss.** The local drill restored data into a fresh database. The follow-up would start from a scheduled backup stored off-host and a clean environment, bring up the API and worker, check an existing approval, and generate a new report with document citations. Record how long recovery took and how recent the restored data was. When planning recovery, identify the source for each piece of state, including report history, document sources, and the retrieval index. See [AWS guidance on test restores](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp04.html) and [recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html).
- **Exercise backpressure during a burst.** The app already bounds queue capacity. A staging drill would send a small burst while the worker is slow, verify that accepted jobs drain and excess requests are rejected without creating jobs, and check that reviewers can still open and approve existing reports. See [AWS guidance on limiting retries](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp03.html).
- **Extend the queue incident demo with user-facing monitoring.** The current release check runs on deploy. A periodic synthetic check from outside the app could exercise report generation after deployment too, while queue wait and failure details help locate the cause. See [Google SRE guidance on practical alerting](https://sre.google/sre-book/practical-alerting/).

### GitHub and AWS options for selection

Use GitHub Actions and AWS as the working assumption. The AWS deployment target remains open. These options are for discussion alongside the two selected demos.

- **A · Recreate staging from version-controlled infrastructure.** Define the smallest usable environment as code, covering the public HTTPS entry point and the private runtime dependencies. Provision a separate clean environment, deploy the app, and run the normal release check from outside it. This demonstrates that staging can be recreated independently of a developer's laptop or console history. See [AWS operations as code](https://docs.aws.amazon.com/wellarchitected/latest/framework/ops-operations-as-code.html).
- **B · Verify who can deploy from GitHub to AWS.** Use GitHub OIDC to obtain short-lived AWS credentials scoped to the staging deployment role. Prove that a pull request runs its checks without permission to deploy and that an authorized staging workflow can deploy through the restricted role. This tests the real permission boundary between CI and cloud changes. See [GitHub OIDC for AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws).
- **C · Rotate one runtime credential.** In a disposable staging environment, change a service credential, have the running service pick up the replacement through its normal deployment mechanism, and verify a real report completes with the new credential. Verify the old credential is rejected and the value stays out of logs. If ECS injects secrets as environment variables, a new task is needed to pick up the replacement. See [AWS ECS secret handling](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/specifying-sensitive-data.html).
- **D · Recover staging from a real cloud backup.** Use the full recovery exercise above. If we choose RDS, restore to a new database instance, reconnect the application in an isolated environment, and verify old approvals and a new report. This drills recovery after losing the database, complementing the selected demo for a failed release against an intact database. See [AWS RDS snapshot restore](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_RestoreFromSnapshot.html).

### Serverless staging direction

The learner selected AWS Lambda and DynamoDB for staging. The [serverless runbook](../serverless/README.md) documents the new implementation, local tests, GitHub deployment, and AWS verification boundary. The EC2 and PostgreSQL implementation below remains a separate baseline. AWS resources have not been created for the serverless implementation.

Local verification passed nine serverless tests with DynamoDB Local and a separate 61-test PostgreSQL regression run. The serverless suite covered the HTTP release workflow, API Gateway adapter, refresh replay, job lease fencing, queue capacity, recovery after a data-format change, and compatible deploy rollback. It checked the native vector API contract with an SDK stub rather than an emulator. Both CloudFormation templates passed lint, and the lifecycle script passed mocked `-WhatIf` checks. The local Docker test image used the previously verified Python base because public ECR certificate validation failed in WSL. The AWS Lambda base image, real `SearchVectors` index, HTTPS deployment, SNS notification, and PITR restore remain cloud verification steps.

- **Runtime.** Package the API and worker as Lambda-compatible Docker images, build and test them in GitHub Actions, publish the images to ECR, and verify the deployed HTTPS endpoint. Keep the worker invocation separate from the API. Use EventBridge Scheduler initially to wake the worker. Query an index for waiting jobs and use a conditional claim so concurrent invocations cannot publish the same job twice.
- **Application data.** Move accounts, project membership, token sessions, reports, approvals, jobs, audit events, and spending records to DynamoDB. Define the access patterns and keys before changing storage. Use conditional writes and transactions for refresh rotation, revision checks, claims, and send approval. Check token expiry in the application even when DynamoDB TTL is enabled for cleanup.
- **Retrieval.** Store embeddings on document chunk items and use a native DynamoDB vector index in on-demand mode. Query top-k with `SearchVectors` and cosine distance. Scope the index search by project and filter by approval and effective date. Check project membership before querying, and recheck the current document state before using a result because index updates are asynchronous. CloudFormation supports `VectorIndexes`. Keep Week 6 retrieval behavior in the staging release check. See [DynamoDB vector indexes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/VectorSearch.html).
- **Demos and verification.** Stop and resume scheduled worker invocations for the queue recovery drill. Use an item-format change for the roll-forward drill, and verify an existing approval and the original queued report. Exercise the operational database APIs against DynamoDB Local. The local emulator ignores vector indexes and does not support `SearchVectors`. Run the retrieval smoke test on AWS after the native index becomes active and the seeded vectors are searchable. If the restore drill is included, restore DynamoDB to a separate table and verify the workflow after the vector index rebuilds. See [DynamoDB Local limitations](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.UsageNotes.html) and [index synchronization](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/VectorSearchDataSync.html).

### Previous Fargate proposal

The Fargate layout below is a candidate. See the short-lived staging option that follows for the learner's time and cost constraints.

- **GitHub Actions, IAM OIDC, and ECR** for PR checks and an authorized staging deploy. Build and push the reporting image, deploy it by digest, and run the existing release check against the staging URL. Give the deploy job a scoped role with temporary credentials.
- **ECS on Fargate** for separate API, worker, and Jira mock services, initially one task each. The services can use the same image with different startup commands. Use an ECS standalone task from the release image for migrations, with separate database permissions. Keep the report queue in PostgreSQL so the demos exercise the existing job and approval flow.
- **VPC, security groups, ALB, and ACM** for an HTTPS entry point to the API. Use a staging subdomain in the existing DNS provider or Route 53. Give Jira an internal service name and keep RDS private. The worker needs an outbound route to OpenAI for live model runs. Choose the network layout after comparing costs and organization constraints.
- **RDS for PostgreSQL 16 with pgvector** for durable reports, approvals, jobs, and document vectors. Enable automated backups. For the recovery exercise, restore into a separate DB instance and verify it through an isolated staging deployment.
- **Secrets Manager and CloudWatch with SNS email** for runtime credentials, logs, and alert delivery. Have a monitor independent of the worker publish queue status to CloudWatch. Send notifications on alarm and recovery, and distinguish missing monitor data from a healthy queue.
- **CloudFormation** as the proposed first infrastructure-as-code tool. Keep the initial environment to one region and compare Fargate, ALB, RDS, and network egress setup costs before provisioning. AWS resources and the DNS name remain unprovisioned.

### Short-lived staging option for the demo

The learner expects to provision AWS resources the day before the demo and tear them down afterward. Prepare the infrastructure template, scripts, CI checks, and local rehearsals in advance. Cloud provisioning remains a separate step for the agreed demo window.

The EC2 and Compose implementation is tracked in the [staging runbook](../staging/README.md). It includes the local checks, AWS provisioning and teardown, and the failure rehearsals.

Local verification on 2026-12-28 passed all 59 Week 7 tests with Docker and PostgreSQL/pgvector. The container rehearsal verified password rotation and restricted runtime permissions, queue saturation and recovery, a real schema rename followed by a corrected app image, and restoration into a fresh database. The CloudFormation template passed lint, the hosted Compose configuration passed validation, and PowerShell lifecycle dry runs used a stub AWS CLI. The GitHub-to-AWS deployment, public HTTPS, SNS email, and RDS snapshot restore still need first-run verification in AWS. No AWS resources were provisioned.

- **Proposed smaller layout.** Use one EC2 instance to run API, worker, Jira mock, and a queue monitor as separate Compose services. Caddy serves the staging subdomain over HTTPS. Keep PostgreSQL on private RDS with pgvector so state survives replacement of the application host. GitHub Actions uses OIDC, ECR, and Systems Manager Run Command for deployment. Preserve an actual email alert path for the queue drill.
- **Lifecycle.** Use CloudFormation to define the resources, with thin PowerShell wrappers for `up`, `verify`, and `down`. `up` checks the AWS account and region, deploys the staging stack, and waits for readiness. `verify` runs the existing release check over HTTPS. `down` displays the exact demo stack, waits for confirmation, deletes that stack, and checks what remains. Decide explicitly whether to keep a backup for the recovery drill and when to remove it. Check for retained snapshots, images, and logs after teardown.
- **Demo schedule.** Before the cloud window, rehearse Compose deployment and both selected failure scenarios locally. The day before the demo, leave time to verify AWS permissions, DNS and HTTPS, alert delivery, and the full report workflow. A restore exercise, if selected, uses an isolated target and deletes that target after verification.
- **Trade-off.** The API and worker share one EC2 host. This layout can exercise worker failure, migration recovery, and replacement of the whole host. A host outage interrupts the services on it. Decide the region, DNS access, and cost estimate before provisioning.

### Design criterion from Week 6

The learner cited an early Week 6 implementation that returned the entire small document corpus in place of retrieval. They had that implementation redone with embeddings and vector search. The example sets a design standard for Week 7. Start from how the deployed service will run and fail, then use the starter kit to exercise the smallest meaningful version of the operational mechanism. The size of the fixture can simplify the demo. The demo still needs to prove the operational behavior it claims to cover.

## Learning tracker

Use the [learning master](../learning-docs/MASTER.MD) when resuming lessons. It holds the syllabus, milestones, learner questions, and current progress.

## How we work

1. Discuss implementation decisions together, focusing on behavior, cost, and maintenance. Use concrete scenarios, such as what happens to a queued report during a release. Track the scope and open questions for follow-up work here, and use the [implementation brief](implementation/brief.md) for detailed decisions and verification.
2. The implementation agent builds and verifies the full agreed scope, handling routine implementation details.
3. Walk through the working implementation together. The learner asks questions and requests changes as needed. Use the actual code, pipeline, and runtime evidence to explain how it works.

The `learning/` folder here contains the original release overview. Use `implementation/` for decisions and verification. Use the repository's run instructions and evidence when documenting what actually shipped.

## SQS cutover

- The serverless queue uses DynamoDB Streams, a dispatcher, SQS and a dead-letter queue. Both EventBridge schedules are removed. DynamoDB retains report and job state, transactional publication and worker leases.
- The recovery drill interrupts one synthetic report after Jira retrieval. Verify a second delivery reaches Ready with the original job ID and one report. Use the DLQ test to verify failed status after the delivery limit and protect a job from stale messages.
- Local verification passed 20 serverless tests with DynamoDB Local, 67 PostgreSQL and starter regression tests, and 7 demo UI tests. CloudFormation lint and the rendered architecture and recovery slides also passed. The test exercises an interrupted worker, redelivery, repeated delivery after a saved report, a failed SQS dispatch, and DLQ finalization.
- The AWS cutover passed the synthetic HTTPS release check with zero EventBridge schedules in the stage. Native DynamoDB vector search returned results for all three projects after indexing 15 documents. Sprint 12 reports for ALPHA, BETA and GAMMA passed generation with real model usage, approval, and simulated send. The application estimated 5,071 microUSD for those three reports, excluding indexing.
- The staging DLQ drill used three unacknowledged SQS receives for a synthetic job. SQS moved it to the DLQ, the app marked it failed, and CloudWatch entered ALARM.
- In the AWS recovery drill, the first worker invocation stopped after Jira retrieval. SQS delivered the same job again after its visibility timeout. Attempt two published one report, and a duplicate delivery preserved that report and its revision. The pre-cutover report stayed readable, and staging denied cross-project access to the report, job, and trace.
- The cutover, replay and rollback procedure and paid smoke command are in the [serverless runbook](../serverless/README.md). The [demo deck](../presentation/index.html#recovery) and [speaker notes](../presentation/SPEAKER_NOTES.md) use the new queue flow. The earlier release evidence covers the scheduled worker.
