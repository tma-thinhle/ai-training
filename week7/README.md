# Week 7 reporting runtime

[Submission packet](reports/submission-for-week7/README.md) · [Demo runbook](DEMO.md) · [Demo slides](presentation/index.html)

[Week 7 presentation (VI)](presentation/index.html) opens directly in a browser. The [speaker notes](presentation/SPEAKER_NOTES.md) contain the narration for the AWS architecture, release and recovery diagrams.

[Week 7 demo](DEMO.md) describes the UI walkthrough, real API probes, injection fixture and resource-machine verification checklist.

[Serverless staging](serverless/README.md) documents the Lambda and DynamoDB deployment, local tests, and operational checks.

Week 7 carries its own copy of the reporting app, worker, Jira mock, and tests. It uses the `week7` database schema and `WEEK7_*` settings. The app reads `week7/.env` and process environment values, and uses shared synthetic fixtures under `data/`.

## Local baseline

From the repository root, start Week 7 with its pgvector database and synthetic Jira service.

```powershell
docker compose -f week7/compose.local.yml up --build -d
docker compose -f week7/compose.local.yml ps -a
```

The one-shot setup service initializes the database, loads the source documents, and indexes the dedicated synthetic release project. PostgreSQL and Jira stay on the Compose network. The API binds to loopback because local HTTP sends account credentials without TLS. A hosted environment needs HTTPS before it can accept account credentials.

Provision local accounts from a trusted terminal. The command prompts for a password. An operator with database access can add memberships using the same command.

```powershell
docker compose -f week7/compose.local.yml run --rm setup python -m week7.setup invite local-author ALPHA member
docker compose -f week7/compose.local.yml run --rm setup python -m week7.setup invite local-reviewer ALPHA pm
docker compose -f week7/compose.local.yml run --rm setup python -m week7.setup invite release-check-requester RELEASECHECK member
docker compose -f week7/compose.local.yml run --rm setup python -m week7.setup invite release-check-reviewer RELEASECHECK pm
```

Open [Weekly reports](http://127.0.0.1:8007/) and sign in using an invited account. Use separate browser profiles to exercise a two-person review. Access tokens are kept in the page's memory and expire after ten minutes. A rotating HttpOnly refresh cookie restores a session after reload. Hosted staging uses a Secure cookie over HTTPS. Sign out, disable the account, or reset its password to revoke its sessions. For older local databases, run the setup `init` step before starting the updated API.

Each release account has its own password and project role. The release check signs in through the same endpoint and uses short-lived bearer tokens. The release project uses a controlled model at the provider boundary and runs the ordinary worker, Jira HTTP client, pgvector search, and approval flow.

Set `WEEK7_RELEASE_REQUESTER_PASSWORD` and `WEEK7_RELEASE_REVIEWER_PASSWORD` in the terminal from which you run the check. The ordinary release check does not need an OpenAI key.

```powershell
python -m week7.release_check http://127.0.0.1:8007
```

For a paid local run on an ordinary project, set `OPENAI_API_KEY`, `WEEK7_ENABLE_MODEL_CALLS=1`, `WEEK7_MODEL`, `WEEK7_DAILY_MICROUSD`, `WEEK7_EVALUATION_MICROUSD`, and the configured provider rates before starting Compose. The rate variables are `WEEK7_INPUT_MICROUSD_PER_MILLION`, `WEEK7_OUTPUT_MICROUSD_PER_MILLION`, and `WEEK7_EMBEDDING_MICROUSD_PER_MILLION`. One dollar is one million microdollars. When a call's outcome is unknown, its reservation stays charged to the estimated allowance for that day. Prepare ordinary project document embeddings after startup.

```powershell
docker compose -f week7/compose.local.yml exec worker python -m week7.setup index
docker compose -f week7/compose.local.yml logs -f worker
```

Use `docker compose -f week7/compose.local.yml down` to stop the services and retain the database volume. The worker stops claiming jobs on shutdown. An interrupted report becomes eligible for reclaim after its lease expires. The newer claim has exclusive permission to publish the report.

## Local release controller

See the [short-lived AWS staging runbook](staging/README.md) for the GitHub Actions pipeline, lifecycle scripts and local failure rehearsals.

Build a candidate from a clean checkout with `python -m week7.candidate --base <verified-commit>`. Configure `WEEK7_TEST_DATABASE_URL` to an isolated `week7_test` database with pgvector. Required tests must run and pass. The candidate records the tested commit, schema fingerprint, and exact local Docker image ID. Use `--live` only when authorized to run paid evaluation. It requires a disposable `WEEK7_EVAL_DATABASE_URL` ending in `week7_eval`, local Jira, and the shared spending ledger configured in `WEEK7_BUDGET_DATABASE_URL`.

Run the local regression suite with `python -m pytest -q week7/tests` against that disposable database. The [GitHub Actions template](ci/week7-checks.yml) lives inside Week 7 and needs registration under `.github/workflows/` when enabling hosted CI.

After bootstrapping the local accounts above, run `python -m week7.deployment <path-to-release.json>` with the two release account passwords in the environment. The controller serializes releases, checks the image ID, skips database initialization on unchanged schema, and verifies a real report. A failed same-schema release restores and verifies the prior version. A schema change is treated as requiring human recovery until compatibility is verified. Local deployment state lives in `week7/.runtime/`.

Run `python -m week7.operations` from a shell whose `WEEK7_DATABASE_URL` reaches the same PostgreSQL instance. It emits local structured notifications and resolution messages. A hosted alert destination still needs configuration.

## Database recovery drill

Use a PostgreSQL client on a network that can reach the database. Set the normal libpq connection settings for the source database and give the backup directory restricted permissions. In hosted staging, schedule the dump daily and keep the backup destination separate from the app host.

```bash
pg_dump --format=custom --file=/path/to/backup/reporting.dump
createdb reporting_recovery
pg_restore --exit-on-error --single-transaction --no-owner --no-privileges \
  --dbname=reporting_recovery /path/to/backup/reporting.dump
```

Use a fresh recovery database on a PostgreSQL instance with pgvector. Verify the restored reports, approval records, and indexed chunks there before switching the app's database connection.

See the [implementation decisions](personal-docs/implementation/brief.md) for the staging behavior and acceptance checks.
