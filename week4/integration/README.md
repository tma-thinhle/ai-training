# Opt-in PostgreSQL verification

These 16 checks use real PostgreSQL/pgvector with manually constructed 1536-number
vectors. They make no model calls and do not measure semantic retrieval quality.
The default test run **skips** them before reading connection settings.

Coverage includes committed visibility from another connection, scoped ingestion,
shared vectors, chunk-ID reuse and moves, stale/concurrent updates, late-failure
rollback, real cosine ordering, project filtering before top-k, permission changes,
foreign keys/cascade scope and vector constraints. The HTTP check uses a public
dummy bearer token to exercise supplemental case `W4-NEG-05` against the real
test database without creating a provider client. It does not test deployed HTTPS.

## Database setup

Prepare an **empty disposable database** named `w4_test_*`, for example
`w4_test_week4`, with pgvector already installed in `public`. Use an account that
can create/drop its own schema. The suite does not create databases/extensions.

Supply only `WEEK4_TEST_DATABASE_URL`. The suite never falls back to the application
`DATABASE_URL` or root `.env`. It refuses a database without the required name
prefix and refuses any existing `week4` schema. It creates the schema/tables and
synthetic rows inside one setup transaction, then marks ownership with a random
schema comment. Each check gets fresh test data.

Cleanup rechecks the database name and ownership marker before dropping only that
test-owned `week4` schema. No existing schema is reset or adopted. An interrupted
run may leave the schema behind; inspect the disposable database before manually
removing it. A later run will refuse to overwrite it. Do not run applications or
parallel test invocations against this disposable database during verification.

## Run

Store the disposable connection URL locally in the ignored file
`week4/.secrets/postgres-test-url` (one line, URL only). Load it without putting the
credential in shell history or terminal output:

```powershell
$env:WEEK4_TEST_DATABASE_URL = (Get-Content -Raw -LiteralPath week4/.secrets/postgres-test-url).Trim()
python -B -m pytest -q -x -p no:cacheprovider week4/integration --week4-postgres
```

That explicit flag permits writes and cleanup in the selected disposable database.
Connections use a 10-second connection/statement timeout and a 5-second lock timeout.
Keep the setting/file private. Nothing here has been run against EC2 yet.

Offline guard checks are in `week4/tests/test_postgres_guards.py`. They verify
opt-in, target checks, setup ownership and cleanup refusal using mocks. Passing
those checks or collecting/skipping this suite does not verify SQL execution.

The commit/rollback checks use the actual application transaction contexts, as
described in [Psycopg's transaction documentation](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).
