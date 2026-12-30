# Week 7 serverless staging

The HTTPS endpoint serves the existing workspace and API from the same origin. An API Gateway HTTP API invokes FastAPI through Mangum. An independent scheduled Lambda processes the DynamoDB queue. It invokes a private, read-only Jira mock through AWS IAM. A second schedule monitors queue age and expired worker claims. The stage uses DynamoDB for application state and the native cosine vector index for document search.

The worker queries keyed queue partitions, takes a conditional lease, and publishes the report and terminal job status in one DynamoDB transaction. Report revisions, approval and send are conditional on the current report and project membership. Access and rotating refresh tokens are stored as hashes, and expiration is checked during authentication. The DynamoDB TTL is for cleanup.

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

Open `http://127.0.0.1:8007/`. The local seeded requester is `release-check-requester` with password `local-release-requester-password`. The local reviewer is `release-check-reviewer` with password `local-release-reviewer-password`. Use separate browser profiles. Local startup provides no vector-search emulator and does not start a report worker. Use the integration suite to exercise the worker locally or the HTTPS release check to exercise the real AWS search and scheduler. The cloud deployment generates its own distinct passwords.

## Hosted staging lifecycle

Prepare an approved AWS sandbox account, a region, a GitHub repository, and that account's existing GitHub OIDC provider. Configure the GitHub environment **week7-staging** to allow the **week7** branch only. This setup uses the managed API Gateway HTTPS hostname.

Install the operator-side dependencies in the active Python environment with `python -m pip install -r week7/requirements.txt -r week7/serverless/requirements.txt`. The PowerShell lifecycle script uses AWS CLI for provisioning and this Python environment for the release check.

1. Run the registry step. Use the resulting reference-only JSON as the GitHub environment variable `WEEK7_LAMBDA_CONFIG`.
   In **Settings → Environments → week7-staging**, choose **Environment variables** and paste the complete JSON file contents. The release job reads the variable from `vars` and validates its `region`, `role`, and `repository` fields before assuming the AWS role.
2. Dispatch **Week 7 serverless** with **publish_only** checked on the **week7** branch. The workflow builds a Linux x86-64 image, tests it with DynamoDB Local, and publishes that exact image to ECR. Copy the image digest and commit from the workflow summary.
3. Run the `up` step with the published digest. It creates the Lambda functions, HTTP API, DynamoDB table and vector index, schedules, alerts, and generated release credentials. It seeds the release accounts and documents, waits until an actual `SearchVectors` query returns the approved release document, then runs the HTTPS workflow.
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

Use the runtime configuration to change the worker schedule without touching the API or queue:

```powershell
$env:WEEK7_LAMBDA_CONFIG = Get-Content -Raw week7/.runtime/week7-demo-serverless.lambda.json
python -m week7.serverless.cloud pause-worker
# Generate a report, wait for the alarm, and note the job ID.
python -m week7.serverless.cloud resume-worker
# Confirm that the original job reached Ready and SNS delivered the OK notification.
```

Model calls on ordinary projects require an explicit OpenAI secret ARN, model, budget, and pricing parameters on `up`, plus an authorized indexing run. The release project uses the existing synthetic provider fixture. To index ordinary projects, install the Week 7 and serverless requirements, set `WEEK7_DDB_TABLE` and explicitly configure the live model and its limits for the operator process, and run `python -m week7.serverless.setup index-ordinary-projects`. An authorized operator with access to the table can use `setup invite <actor> <project> <member|pm>` or `setup disable <actor>`. The password prompt runs locally.

Review actual AWS state before a roll-forward or rollback. The local test exercises a version-one approval with the version-two reader and verifies that the existing queued job remains claimable.

For a cloud recovery drill, keep the source staging active. Choose a different demo stack name, then run `restore-table -SourceConfig <source-config.json>` with the target's account, region and stage arguments. Provision the target registry, publish the candidate to its registry and run `up -UseRestoredTable`. The target has separate Lambda functions and an isolated restored table. Wait for native retrieval readiness, verify a previously approved report and generate a new one, then tear down the target with `down -RemoveRestoredTable`. The command deletes the restored table only after confirmation. DynamoDB PITR needs a restorable point after the known approval was created.

```powershell
./week7/serverless/Stage.ps1 down @stage -WhatIf
./week7/serverless/Stage.ps1 down @stage
```

Teardown requires the exact stack name and deletes staging before the ECR registry. Remove any separately restored tables or manual backups after verification. The supplied GitHub OIDC provider is shared account infrastructure and is outside both stacks.
