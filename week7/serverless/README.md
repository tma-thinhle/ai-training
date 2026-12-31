# Week 7 serverless staging

The HTTPS endpoint serves the workspace and API from the same origin. API Gateway invokes FastAPI through Mangum. The API saves the job and its dispatch marker in one DynamoDB transaction. DynamoDB Streams invokes the dispatcher, which forwards the job ID and marker to SQS. SQS invokes the worker, which uses IAM to invoke the private, read-only Jira mock. DynamoDB also stores application state and the native cosine vector index.

The worker claims only the delivered job. A conditional lease fences concurrent workers, and one transaction publishes the report and terminal job status. Repeated delivery after publication exits without regenerating the report. A failed invocation leaves its message available again after the 750-second visibility timeout. Three deliveries can run the report from the beginning before SQS routes the message to the DLQ. The dispatcher finalizes exhausted jobs and emits a CloudWatch alert. A repeated model call may incur charges if the previous invocation stopped before publishing. Report revisions, approval and send remain conditional on the current report and project membership.

## Local tests

From a Bash shell with Docker, run the serverless integration tests with an isolated DynamoDB Local container.

```sh
bash week7/serverless/test-local.sh
```

An already built image can be passed as the first argument. This was used for tests on a workstation where the public Lambda image registry certificate did not validate:

```sh
docker build --provenance=false --build-arg BASE_IMAGE=week7-reporting:staging-tests \
  -f week7/serverless/Dockerfile -t week7-serverless:local .
bash week7/serverless/test-local.sh week7-serverless:local
```

The alternate image exercises Python dependencies, HTTP handlers, and DynamoDB operations. The actual AWS Lambda base image remains the GitHub build target. The test suite uses DynamoDB Local for persistence and transactions, a controlled model, and a fixture for the missing vector service boundary. A botocore Stubber test checks the native `SearchVectors` request and response shapes. AWS implements the actual ranking. The local emulator cannot verify native index creation, propagation, ranking, or AWS IAM.

To inspect the sign-in screen and API over local HTTP, start the workspace and initialize its disposable table.

```sh
docker compose -f week7/serverless/compose.yml up -d db api jira
docker compose -f week7/serverless/compose.yml run --rm setup
```

Open `http://127.0.0.1:8007/`. The local seeded requester is `release-check-requester` with password `local-release-requester-password`. The local reviewer is `release-check-reviewer` with password `local-release-reviewer-password`. Use separate browser profiles. Local startup provides no vector-search emulator and does not start a report worker. The integration suite exercises stream and queue deliveries in Python. The HTTPS release check exercises the AWS queue and native vector index. The cloud deployment generates its own distinct passwords.

## Hosted staging lifecycle

Prepare an approved AWS sandbox account, a region, a GitHub repository, and that account's existing GitHub OIDC provider. Configure the GitHub environment **week7-staging** to allow the **week7** branch only. This setup uses the managed API Gateway HTTPS hostname.

Install the operator-side dependencies in the active Python environment with `python -m pip install -r week7/requirements.txt -r week7/serverless/requirements.txt`. The PowerShell lifecycle script uses AWS CLI for provisioning and this Python environment for the release check.

1. Run the registry step. Use the resulting reference-only JSON as the GitHub environment variable `WEEK7_LAMBDA_CONFIG`.
   In **Settings → Environments → week7-staging**, choose **Environment variables** and paste the complete JSON file contents. The release job reads the variable from `vars` and validates its `region`, `role`, and `repository` fields before assuming the AWS role.
2. Dispatch **Week 7 serverless** with **publish_only** checked on the **week7** branch. The workflow builds a Linux x86-64 image, tests it with DynamoDB Local, and publishes that exact image to ECR. Copy the image digest and commit from the workflow summary.
3. Run the `up` step with the published digest. It creates the Lambda functions, HTTP API, DynamoDB table and vector index, SQS queues and triggers, alerts, and release credentials. It seeds the release accounts and documents, waits until an actual `SearchVectors` query returns the approved release document, then runs the HTTPS workflow.
4. Confirm the SNS email invitation. Replace `WEEK7_LAMBDA_CONFIG` with the updated JSON that includes the URL and references to the release credentials.
5. For a subsequent release, dispatch the same workflow with **publish_only** unchecked. It updates the existing function images, verifies their digests, waits for native vector search, and runs the HTTPS release check. Infrastructure changes still go through CloudFormation. If the previous deployment reports the same data format and all functions used the same artifact, the workflow restores and verifies the previous digest on failure. If compatibility is unknown, inspect the running artifacts and persisted records before rolling forward. Bump the persisted format version when a release changes it incompatibly.

From PowerShell 7 at the repo root:

```powershell
$stage = @{
    Stage = 'week7-demo-serverless'
    Account = '<aws-account>'
    Region = '<region>'
}
./week7/serverless/Stage.ps1 registry @stage -Repository '<owner/repo>' -OidcProviderArn '<provider-arn>'
# Run the publish-only workflow and copy its outputs.
./week7/serverless/Stage.ps1 up @stage -ImageUri '<ecr-image@sha256:digest>' -Commit '<sha>' -AlertEmail '<email>'
./week7/serverless/Stage.ps1 verify @stage -Commit '<sha>'
```

If the registry stack already exists and you need to recreate the initial JSON for the publish-only workflow, run `./week7/serverless/Stage.ps1 registry-config @stage`. It reads the existing stack outputs and writes the initial configuration locally. Use it before the first `up`, which writes the full configuration with the staging URL.

If AWS denies `sts:AssumeRoleWithWebIdentity`, compare the `sub` and `aud` printed by **Show GitHub OIDC subject** with the registry deploy role's IAM trust policy. The workflow prints the two claims and keeps the token out of the log. For an immutable subject of the form `repo:owner@OWNER_ID/repo@REPO_ID:environment:week7-staging`, run the `registry` command again with the observed exact `-OidcSubject`. If the workflow emits the previous format, pass the GitHub repository name with the exact casing shown in the claim. See [GitHub OIDC subjects](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims).

### Migration from the scheduled worker

Pause new report submissions during the change and verify the old worker has drained existing jobs. Save the previous CloudFormation template, image digest, and commit. Deploy the new image in **publish only** mode and run `Stage.ps1 up` with that digest. The stack update replaces both schedules with event source mappings and queue alarms. Refresh the GitHub variable with the new JSON, including `worker_source`, before resuming image-only releases. If a job was queued before Streams was enabled, use `python -m week7.serverless.cloud replay-queued` to send the still-waiting jobs again. This command is also useful after a dispatch incident.

For a cutover rollback, stop submissions and disable the SQS worker trigger. Wait for in-flight workers to exit. Restore the previous template and image together, then verify the old worker can process jobs before reopening submissions. Check job state and DLQ status before replacing queue resources. The regular image-only rollback applies to later releases on the same infrastructure.

### Queue recovery drill

#### One-minute alarm and SNS demo (no deployment)

To test the alert path without waiting for a queue failure, run this local operator panel with the active Python environment and staging AWS credentials:

```powershell
python -m week7.serverless.alarm_demo
# Optional: --config week7/.runtime/<stage>.lambda.json --port 8008 --profile <aws-profile>
```

Open **http://127.0.0.1:8008**. The panel reads the stack's `QueueAlarm` and `Alerts` resources, shows confirmed/pending SNS subscription counts, and provides **ALARM → SNS**, **OK → SNS**, and refresh buttons. Confirm the SNS email subscription first. Click ALARM, inspect CloudWatch history and the subscribed inbox, then click OK. If already ALARM, click OK first. This uses real AWS alarm state changes and the existing SNS actions; it does not publish directly to SNS, pause workers, or simulate a queue failure. It runs locally so the hosted API does not need new permissions or deployment.

The operator credentials need `sts:GetCallerIdentity`, `cloudformation:DescribeStackResource`, `cloudwatch:DescribeAlarms`, `cloudwatch:DescribeAlarmHistory`, `cloudwatch:SetAlarmState`, and `sns:ListSubscriptionsByTopic`. State changes are limited to the demo stack's queue alarm. The panel does not modify IAM, subscriptions, or alarm configuration. It reports accepted state changes and AWS history, not confirmed email delivery.

AWS documents that [SetAlarmState](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_SetAlarmState.html) invokes configured actions when state changes; a metric alarm can return to its measured state within seconds. Use history and the inbox as evidence. This demonstrates the **manual alarm → SNS path**, not queue detection or worker recovery. Stop the local panel with Ctrl+C.

For an interactive menu, activate the Python environment with the serverless dependencies and use your staging AWS credentials. From the repository root run:

```powershell
./week7/serverless/Recovery-Drill.ps1
# For a different demo stack or Python executable:
./week7/serverless/Recovery-Drill.ps1 -ConfigPath week7/.runtime/week7-demo-example.lambda.json -Python .venv/Scripts/python.exe
# Preview the menu and commands without calling AWS:
./week7/serverless/Recovery-Drill.ps1 -DryRun
```

The menu uses the same deployment config as the commands below. Choose **1** to pause and wait 25 seconds, create a **RELEASECHECK sprint 1** report in the workspace, then choose **2** and paste its queued job ID. For the queue-stall case, leave the source paused until CloudWatch records **ALARM**. Choose **3** to resume and follow the same job in activity and worker logs. Verify **Ready** and alarm **OK** separately; for interruption, allow about **12m30s** for redelivery. Choose **4** to show the checklist. The pause affects all jobs on this stack. The script does not automatically resume on exit, so an alarm drill can remain paused; it warns if this session paused without resuming. Reopen the menu and choose **3** to recover.

For a 2–3 minute presentation, run the drill ahead of time and keep job activity, worker error logs, and CloudWatch alarm history open. Explain that the evidence comes from the earlier rehearsal. The menu does not read or certify those signals automatically; opening the report confirms it is readable, while uniqueness requires checking persisted records or the existing recovery test.

Use a synthetic RELEASECHECK sprint 1 job. Pause the worker source and wait 25 seconds for any outstanding SQS long polls to finish. Create the job through the workspace and confirm it is still queued before arming the interruption. The interruption applies once to that fixture job and occurs after Jira retrieval.

```powershell
$env:WEEK7_LAMBDA_CONFIG = Get-Content -Raw week7/.runtime/week7-demo-serverless.lambda.json
python -m week7.serverless.cloud pause-worker
# Generate the RELEASECHECK report and set $jobId to the queued job ID.
python -m week7.serverless.cloud interrupt-report --job-id $jobId
python -m week7.serverless.cloud resume-worker
```

Keep the job ID, the first failed invocation log, and the later Ready event for the same job. Allow approximately 12 minutes 30 seconds for the first redelivery. To demonstrate the queue age alarm separately, keep the worker paused until CloudWatch records ALARM, then resume and check both Ready and OK.

### Paid report smoke test

Model calls on ordinary projects require an explicit OpenAI secret ARN, model, budget, and pricing parameters on `up`, plus an authorized indexing run. The release project uses the existing synthetic provider fixture. To index ordinary projects, install the Week 7 and serverless requirements, set `WEEK7_DDB_TABLE` and explicitly configure the live model and its limits for the operator process, and run `python -m week7.serverless.setup index-ordinary-projects`. An authorized operator with access to the table can use `setup invite <actor> <project> <member|pm>` or `setup disable <actor>`. The password prompt runs locally.

After indexing, use two distinct staging accounts with access to all three projects. The reviewer needs the PM role in each project. This check creates and sends one simulated report for each project, verifies Jira and document evidence and measured model output, and prompts for both passwords locally.

```powershell
python -m week7.serverless.cloud verify-live --commit $commit --requester demo-author --reviewer demo-reviewer
```

Review actual AWS state before a roll-forward or rollback. The local test exercises a version-one approval with the version-two reader and verifies that the existing queued job remains claimable.

For a cloud recovery drill, keep the source staging active. Choose a different demo stack name, then run `restore-table -SourceConfig <source-config.json>` with the target's account, region and stage arguments. Provision the target registry, publish the candidate to its registry and run `up -UseRestoredTable`. The target has separate Lambda functions and an isolated restored table. Wait for native retrieval readiness, verify a previously approved report and generate a new one, then tear down the target with `down -RemoveRestoredTable`. The command deletes the restored table only after confirmation. DynamoDB PITR needs a restorable point after the known approval was created.

```powershell
./week7/serverless/Stage.ps1 down @stage -WhatIf
./week7/serverless/Stage.ps1 down @stage
```

Teardown requires the exact stack name and deletes staging before the ECR registry. Remove any separately restored tables or manual backups after verification. The supplied GitHub OIDC provider is shared account infrastructure and is outside both stacks.

On the `week7` branch, include `[deploy week7 staging]` in the head commit message to request the same gated staging deployment on push. Ordinary pushes do not deploy. Manual runs keep the publish-only option.
