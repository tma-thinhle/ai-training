# Short-lived AWS staging

Week 7 uses an EC2 host with separate Compose services, private RDS PostgreSQL with pgvector, GitHub Actions, ECR, and Systems Manager. The CloudFormation stack owns the disposable resources. GitHub uses short-lived AWS credentials. The report path uses the database queue, worker, Jira HTTP mock, retrieval, approval, and simulated delivery. The release project uses the existing controlled model provider. Hosted deployment in this configuration runs the synthetic workflow and leaves paid calls disabled.

## Before opening the AWS window

From a Linux shell with Docker Compose v2, run these commands from the repository root. Both commands create dedicated local Compose projects and disposable databases.

```sh
bash week7/staging/test-local.sh
python3 -m week7.staging.rehearse
```

The rehearsal exercises PostgreSQL and pgvector, the runtime role, credential rotation, job recovery, an actual column rename with an incompatible app, roll forward to a corrected app image, and restore into a fresh database. It listens on local port 18707. The queue probe runs through the same database query used on the host. The rehearsal's data and volumes are removed on exit. Use `--keep` to retain the project for inspection and remove that specific project afterward.

Lint the template with `cfn-lint week7/staging/stack.json`. The GitHub workflow also lints the template and requires the database-backed tests to run without skips.

## Up, deploy, verify

Prepare access to a sandbox AWS account, an existing GitHub OIDC provider in that account, and a staging DNS subdomain. In GitHub, create the environment **week7-staging**, restrict deployments to the **week7** branch, and configure approval protection if available. Use an approved staging branch and preserve the existing repository permissions.

From PowerShell 7 at the repository root, configure AWS CLI with a provisioning identity and the approved region. The examples use placeholder values.

```powershell
$stage = @{
    Stack = 'week7-demo-training'
    Account = '<12-digit-account>'
    Region = '<region>'
}
./week7/staging/Stage.ps1 up @stage -Site '<staging-hostname>' `
    -Repository '<owner/repo>' -OidcProviderArn '<provider-arn>' -AlertEmail '<reviewer-email>'
```

1. Pass `-HostedZoneId` to manage the staging DNS record in an existing Route 53 zone. For another DNS provider, point the staging A record at the reported public IP. Confirm the SNS email subscription. The monitor's missing-data alarm can fire during initial setup, before the first successful deployment.
2. Set the GitHub environment variable `WEEK7_STAGE_CONFIG` to the JSON from `week7/.runtime/<stack>.aws.json`. It has resource identifiers and secret references. Secret values are generated and stored on AWS.
3. Dispatch **Week 7 staging** on branch **week7**. The tested image is transferred between jobs and pushed to ECR. SSM deploys that digest on the host. The workflow verifies the release from the GitHub runner over HTTPS.
4. For an independent check, run `./week7/staging/Stage.ps1 verify @stage`. Use the known commit and the reported release-check job to identify the deployment.

A pull request runs the checks job with read-only repository permission. The deployment job requires the chosen branch and GitHub environment. AWS trusts the exact repository and environment. The deploy role can run commands on the one staging instance. The host uses separate database logins for migration and runtime.

## App accounts and sessions

The app signs users in with an invited username and password. The API issues an opaque access token valid for ten minutes and a rotating refresh cookie. The cookie expires after a day of inactivity, with a seven-day maximum session lifetime. The API stores token hashes and revokes the session if a previously used refresh token is presented again. Project membership and approval roles remain database checks. The browser uses a Secure, HttpOnly, SameSite=Strict cookie on AWS. Loopback Compose alone opts into an HTTP development cookie.

From an interactive, authorized SSM session on the staging host, an operator can invite demo participants or take away access. Passwords are entered interactively.

```sh
sudo python3 /opt/week7/host.py invite --actor demo-author --project ALPHA --role member
sudo python3 /opt/week7/host.py invite --actor demo-reviewer --project ALPHA --role pm
sudo python3 /opt/week7/host.py disable --actor demo-author
```

Use `invite --reactivate` with a new password when restoring access. The two automated release accounts remain scoped to the synthetic release project. The authentication flow is for first-party Week 7 accounts. A wider deployment still needs a decision about organization SSO/MFA, account recovery, and abuse controls at the public edge.

## Rehearse operations

**Queue incident.** Use an authorized SSM session on the staging host. In `/opt/week7`, use `docker compose -f compose.yml -f compose.aws.yml --env-file release.env stop worker`. Create one report and wait for the old-job alarm. Check `journalctl -u week7-probe` for the job ID and compare it with the API. Start the worker again with the same Compose arguments. Confirm the original job reaches Ready with one report and SNS receives the OK transition. CloudWatch's queue metric and SNS delivery need verification on AWS. The local probe can verify the underlying queue and job ID.

**Failed schema release.** The host records `intervention-required` if a schema-changing release fails. Inspect `/opt/week7/deployment.json`, the database schema, and an existing approval. If the old app is incompatible and the data is intact, fix the app against the migrated schema. Dispatch the corrected commit with the failed commit in the workflow's `recover` input. Show that the existing approval opens and the original queued report finishes. Same-schema failures automatically try the last verified digest. For an interrupted host command that still says `deploying`, inspect the active process, image and database first. An operator can then mark that same state record `intervention-required` before authorizing recovery.

**Credential rotation.** Use staging only. Save the former credential securely for an authentication rejection check, version the runtime password in its Secrets Manager secret, then run `python -m week7.staging.remote rotate` with the stage config in `WEEK7_STAGE_CONFIG` and an authorized AWS CLI profile. The host updates the PostgreSQL role, reloads both app processes, and runs the release check. Verify the old credential is rejected. If rotation fails after PostgreSQL accepted the new password, retry rotation with the current Secrets Manager version. Avoid rotating the source credentials during a restore drill.

**Cloud backup and restore.** Before deleting source staging, run `./week7/staging/Stage.ps1 snapshot @stage`. Note an existing approval and the snapshot time. Run `up` with a different demo stack and DNS name, passing `-RestoreSnapshot` and `-SourceConfig` from the original stage. The restored stack uses a fresh private RDS instance and references the source credentials. Use the restore stack's GitHub environment config to dispatch verification. Confirm the existing approval and a new report. Record elapsed recovery time and the snapshot's age. Tear down the recovery stack first so the source secrets remain available throughout the drill.

## Down

Run `./week7/staging/Stage.ps1 down @stage -WhatIf` to see what the stack owns. To delete, rerun without `-WhatIf` and type the full stack name. The database, EC2 host, public IP, image repository, and log group belong to the disposable stack. The template deletes the demo database on teardown. Manual snapshots are listed and require a separate decision. Remove the staging DNS record separately and review AWS billing for remaining resources. The shared GitHub OIDC provider is supplied as an input and has a separate lifecycle.
