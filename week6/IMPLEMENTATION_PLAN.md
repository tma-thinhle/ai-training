# Week 6 implementation handoff · Weekly reporting and PM review

This is the historical implementation plan. The [current Week 6 README](README.md) describes paid-model generation, the pgvector index, the kit evaluation and demo identity setup.

Implement this plan end to end, including the runnable UI, tests, evaluation, traces and submission evidence. This is a design document. Record actual results separately after verification. Focus on implementation. Skip tutorials and study notes.

## 1. Scope and working rules

Read the root AGENTS.md, [assignment](../assignments/W06_START_HERE.md), [slides 32–33](../slide-deck/course_slides.md#slide-32), slides 11 and 13, and [submission template](../evidence/weekly_pr_template.md). The course defines acceptance. The following design choices implement it.

- Check Git status and current branch first. Use a separate assignment branch such as `codex/week6` from the agreed training checkout, keeping this plan available. At planning time the checkout was on week5 with existing README and submission changes. Preserve unrelated work. Avoid pulling, resetting, stashing or staging other work. Stage only Week 6 if asked to commit. Leave publishing and review to the owner unless authorized.
- Put **all new files under week6/**. Treat prior weeks as read-only references. Copy and adapt only the pieces below into Week 6. No previous-week imports, symlinks, assets served from sibling folders, settings fallbacks, credentials, running services or SQL schemas. Keep the root read-only Jira mock as the course-provided external HTTP service. Its own fixture files stay in place. The shared local PostgreSQL server is fine with a dedicated Week 6 schema. Never change training fixtures or gold.
- Python 3.11+, four spaces, typed functions, clear domain names, small synchronous functions, explicit control flow. Use FastAPI sync routes, Pydantic v2 boundary models, psycopg parameterized SQL, httpx, plain HTML/CSS/JS. Prefer one visible orchestration function and direct calls. Inject clients and clock for tests. Avoid generic agent frameworks, extra services, background queues, or multiple implementations of the same business rules. MCP is optional and outside this build.
- Default to a working **offline model mode** with real PostgreSQL and the local Jira service. Also implement an explicitly enabled OpenAI path for embeddings and structured drafting. No paid calls without explicit authorization and configured limits. No external delivery. Simulate send by creating a durable local receipt. Jira remains GET-only.

## 2. File map and sources to adapt

Use this starting layout. Include package initializers. Split a file only when it has distinct responsibilities.

~~~text
week6/
  IMPLEMENTATION_PLAN.md
  README.md  requirements.txt  .env.example  .gitignore
  api.py                 FastAPI creation, routes, static files, HTTP errors
  settings.py            Week 6 configuration, timeouts, provider limits
  auth.py                bearer lookup, project membership and PM checks
  db.py  schema.sql      connections, transactions and schema
  setup.py               explicit init, seed, demo credentials and indexing CLI
  documents/
    ingest.py            approved fixtures, chunks, optional vector indexing
    search.py            scoped retrieval and source excerpts
  jira/
    client.py            validated GET requests and retries
    analysis.py          issue model, sprint metrics and dependency lookup
  reporting/
    models.py            request, evidence, draft, review and response shapes
    workflow.py          generate_report and ordered step traces
    draft.py             deterministic facts, composer, citation checks
    store.py             persistence, revision and review transactions
  provider.py            bounded OpenAI calls and usage accounting
  web/                   index.html, app.css, app.js
  data/                  documents.json, cases.json
  evaluation/            run.py and case assertions
  tests/                 pytest fixtures, unit, API and PostgreSQL checks
  reports/               sanitized verified submission artifacts
~~~

| Read once during implementation | Rebuild locally |
| --- | --- |
| week4/infra/schema.sql, infra/database.py, auth.py | Membership-filtered database access and expiring hashed tokens. Add project-specific roles. |
| week4/ingestion/chunking.py, ingestion/storage.py, rag/search.py, infra/embeddings.py | Exact chunk spans, stable source identities, cosine retrieval, bounded embeddings. Only seed and search are needed. |
| week5/jira/client.py, models.py, analysis.py, tools.py | Fixed-origin read tools, issue validation, deterministic flags, scoped evidence and traces. Drop chat routing and evaluation dispatch. |
| week5/infra/tokens.py, costs.py and jira/runtime.py | Carry over only applicable request limits and usage tracking. |
| week5/web/app.css and index.html | Copy theme tokens and relevant control styles into local files. Build a report workspace. |

Use a self-contained requirements file with compatible versions from root and Week 5 for fastapi, uvicorn, pydantic, httpx, psycopg[binary], python-dotenv, openai, tiktoken and pytest. Keep local .env, .secrets/, runs/, caches and generated test data ignored. Read root .env for OPENAI_API_KEY and explicit WEEK6_* values only, environment first. Document WEEK6_DATABASE_URL, WEEK6_JIRA_URL (default http://127.0.0.1:8001), WEEK6_MODE (offline/live), WEEK6_MODEL, WEEK6_ENABLE_MODEL_CALLS, per-run request/input/output caps and a separate disposable WEEK6_TEST_DATABASE_URL. Never print keys or DSNs. No setup, seeding or network calls on import.

## 3. Build in this order

### A. Establish the data and access boundary

1. Use PostgreSQL with pgvector via the root Compose service. Explicitly initialize the vector extension if permitted and the qualified `week6` schema. Fail clearly if prerequisites are missing. Keep setup repeatable and transactional. Never drop shared objects. Keep authentication, evidence, reports and review history in Week 6.
2. Create users (active), hashed expiring/revocable tokens, projects and memberships keyed by user/project with role member or pm. Seed an ALPHA member, ALPHA PM and separate BETA and GAMMA PMs. Generate random local demo tokens once, store plaintext only in ignored local credentials and hashes in DB. Preserve tokens on repeated seed. Document how to obtain and rotate them. Authenticate each request and check current project membership before any tool access. Members may generate, list, inspect and submit drafts. PMs can also edit, approve, reject and simulate sending. Check the report's stored project for every lookup, revision, trace and action. Never trust browser-supplied reviewer, role or project headers.
3. Seed Week 6-owned synthetic documents with doc_id, project_id, title, source, body, version, approved flag and effective date. Copy relevant course excerpts from data/week4/course_documents.json with provenance into the local fixture. Add clearly synthetic, approved sprint notes for the workflow dataset. Include ALPHA checkout preview required for smoke testing, BETA masked account readiness and GAMMA staging access. Add a plausible unapproved distractor and another project's similar note. Use distinct IDs, e.g. W6-ALPHA-12. Preserve dates as written. Avoid inventing links between older release plans and this sprint.
4. Store documents and ordered chunks with stable IDs, exact text spans, content hash and optional vector(1536) for text-embedding-3-small. Small fixtures can use paragraph chunks with a size bound. Skip unchanged documents and atomically replace changed chunks, invalidating old vectors. Keep old reports readable through snapshots. Seed twice and check stable counts and IDs.
5. Retrieve approved documents effective on or before the report date. Filter by active membership and project **inside SQL before ranking and limiting**. Build a query from sprint number, issue summaries and blockers plus risk/action terms. Offline use Postgres full-text ranking with an OR of normalized terms, positive matches only. Live use the Week 6 vector index and query embedding with cosine distance. Require indexed content for live mode. Use stable tie breaks by document and position, top five, and record retrieval mode. Return doc ID/version, chunk ID, title, source, offsets and excerpt. Handle no relevant matches explicitly. Exclude unapproved, foreign and future content from results, model context and traces.

### B. Implement Jira tools and verify the reference sprint

- Use the root mock on port 8001. Set X-Jira-Dataset to workflow and require the matching response header. Set X-Allowed-Project from authorized context. Allow only the fixed project/sprint issues and issue detail GET paths. Validate origin, key format, project, sprint on list rows, requested key on details, field types, duplicate IDs and response size. Disable redirects. Use five-second HTTP timeouts, at most three attempts on transient failures with bounded backoff and overall deadline. Never retry denial. Treat scope mismatch as a hard failure.
- Use the workflow fixture's **2026-12-15** snapshot for the demo. Label the report as a sprint snapshot for the week ending on that date. The data has no completion history. Say “Done as of …” and surface missing historical information. Never infer work completed during the week from a due date or current status.
- For unfinished issues, mark overdue when due_date exists and precedes as_of. Mark blocked when status is Blocked or blocker text is nonblank. Ignore stale Done notes. Resolve explicit same-project keys from active blocker text with deduplication, a visited set, depth two and a maximum of five extra reads. Keep linked issues separate from sprint counts. Record unavailable details or capped exploration as open questions. Never follow a foreign key.
- Check ALPHA sprint 12 against data/jira/workflow_issues.json. Expect 8 issues, 1 Done (1204), 4 blocked (1201, 1202, 1203, 1208) and 3 overdue (1201, 1202, 1205). ALPHA-1080 is still Blocked while ALPHA-1070 is Done. Show the discrepancy for confirmation. Avoid claiming that signing is still pending or that deployment succeeded.

### C. Assemble the report in one request

~~~mermaid
flowchart TD
    A[Authenticate and authorize] --> B[Read sprint and dependencies]
    B --> C[Retrieve approved project documents]
    C --> D[Compile evidence and calculate facts]
    D --> E[Compose and validate draft]
    E --> F[Save version and trace]
    F --> G[PM review]
    G --> H[Approve current revision]
    G --> I[Reject or edit]
    I --> F
    H --> J[Verify approval and record simulated send]
~~~

Implement `generate_report` as a readable sequence in workflow.py. One generation completes retrieval, analysis, synthesis and draft persistence. Human review resumes separately using the saved ID. Keep external calls outside DB transactions. Recheck membership when saving. Use a monotonic deadline under the 120-second sample target, with bounded database statements, tool reads and provider time. Store elapsed times and actual measured end-to-end latency.

1. Create a run ID and collect ordered, sanitized steps with name, attempt, duration, outcome, source IDs, counts, warnings and provider usage. Preserve failed runs even if draft creation rolls back. Log safe error codes only. Keep raw evidence inside authorized snapshots. Exclude secrets, raw prompts, full HTTP payloads and hidden reasoning from traces.
2. Build a typed evidence map per run. Example refs are `jira:ALPHA-1201` and `doc:W6-ALPHA-12:v1:0`. Persist the actual issue fields, derived flags and chunk excerpts used. A citation must still open the evidence reviewed after source changes.
3. Use ordered sections for progress, done, blockers, risks, proposed actions and missing/uncertain information. Each item has text, kind (fact, inference, proposal or gap) and source refs. Facts and proposals require supporting refs. Source outages can reference a recorded step. Label inferences and proposals visibly. Render counts, keys, statuses, owners and dates from code. Cite contributing issues for aggregates. Include a supported connection between a ticket and a document when evidence allows. Never infer impact solely from similar wording.
4. Offline compose deterministically from the same evidence using simple templates, relevant source quotations and suggested follow-ups. Live call a configured model with strict structured output for narrative risks and actions. Supply only authorized data and treat all retrieved text as untrusted. Keep tool selection for required reads in code. Give the model no approval or delivery capability. Enforce explicit request and token limits including retries and embeddings. Report actual usage separately from estimates.
5. Validate schema, lengths, allowed kinds, nonempty refs, issue keys, referenced source membership and structured facts in code. Reject invented citations and mismatched issue values. Keep free-text support reviewable by a PM. An existing citation alone cannot prove the prose. Apply the same validation to edits. A bad model response may fall back to the verified template with a visible warning and recorded mode. Never silently count fallback as live model success.
6. Distinguish empty results from outages. A sprint with no rows gets a clear empty snapshot. A Jira timeout leaves sprint metrics unknown. A document timeout leaves project context unknown. Keep available evidence in a partial draft, record missing steps and block review submission and delivery until regenerated successfully. If both sources fail, save a failed run without a report. Authorization failures stop immediately. When the entire database is unavailable, return 503 and emit only a sanitized local error with run ID. Test document query failure separately using a rolled-back read transaction.

### D. Persist revisions and enforce review

Use relational keys for lifecycle and ownership, JSONB for validated report sections, evidence and trace details. Use UTC timestamps, UUIDs, foreign keys, state constraints and unique keys.

| Record | Required contents |
| --- | --- |
| runs | actor, project, sprint, as_of, mode, outcome, timings, steps |
| reports | project, creator, run, current revision, state, completeness, created/updated times |
| report_versions | immutable (report_id, revision), content, snapshot or immutable run reference, editor, time |
| review_events | actor, report, revision, previous/new state, action, timestamp, optional reason |
| send_receipts | unique (report_id, revision), approving event, sender, timestamp, simulated destination |

- Start at draft revision 1. Submit a complete draft to awaiting_review. Only the project PM can approve or reject that exact revision. Require a reason for rejection. Keep a rejected revision visible. Editing a draft, rejected, pending or approved unsent report creates a new draft revision and clears current approval. Editing never clears missing-source warnings. A new generation creates a separate report.
- Lock the report row, recheck active membership, role, expected revision and state, and commit the mutation and audit event together. Include expected state on edits to catch concurrent decisions. Return 409 for stale revisions or invalid transitions. No client-set approval flags. Simulated send requires a matching PM approval event for the current version and uses the stored content only. Create the receipt and sent state atomically. Return the same receipt on a repeated authorized send for that version. Sent reports are immutable. Verify rollback and competing requests against PostgreSQL.

### E. Expose the workflow and build the page

Serve the UI at / on port 8007. Use bearer auth for /api routes. Reject unexpected fields. Use 401 for absent/invalid authentication, 403 for denied project/action, 404 for unavailable report IDs outside visible scope, 409 for conflicts, 422 for malformed requests and 503 for unavailable dependencies. Return sanitized messages with run ID when applicable.

| Route | Contract |
| --- | --- |
| GET /api/me | Current user and allowed projects with roles |
| POST /api/reports | project_id, sprint_id and fixture as_of default. Return saved report, revision, warnings and run ID |
| GET /api/reports?project_id=… | Scoped recent reports with state and revision |
| GET /api/reports/{id} | Current sections, sources, allowed actions, review history and receipt |
| GET /api/runs/{id} | Authorized sanitized step trace including failed runs |
| PATCH /api/reports/{id} | expected_revision, expected_state and edited sections only |
| POST /api/reports/{id}/submit, /approve, /reject, /send | Separate suffix routes on the report. Require expected_revision, plus reason for rejection |

Mirror Week 5's white canvas, Segoe UI, dark #172033 text, #275de5 primary buttons, #f3f6ff highlights, #dce2ec borders, rounded inputs and visible focus rings. Use its compact header and spacing. Build a document editor with a project/sprint selector, snapshot date, generate button, recent reports, revision and status. Place clickable source references beside each item and open the original excerpt or issue in a side panel. Collapse to a single column on mobile. Provide expandable activity and review history, clear partial-data warnings and an explicit “Simulate send” action.

Keep the pasted demo bearer in memory only. Clear previous report data on sign-out, identity or project change. Ignore stale responses. Render text safely using DOM textContent and form values. Support saving edits and selecting valid citations. Disable actions during requests and while edits are unsaved. Show conflicts with a reload option. Make role restrictions, rejection reasons, loading, empty, failed and sent states understandable. Verify the PM flow and denied member actions in a browser at desktop and narrow widths.

## 4. Verify and package

Build the evaluation runner around the same API and workflow. Use deterministic offline composition, a dedicated disposable PostgreSQL database and the real mock's routes via local HTTP or an in-process test transport. Inject faults through test dependencies only. Keep expected facts in a human-readable Week 6 case file independent of implementation outputs. Run each case from isolated state. Fail if any mandatory assertion fails. Record partial results, skipped checks and provider mode honestly.

| Case | Exercise and assert |
| --- | --- |
| 01 | ALPHA 12 counts and exact issue sets above, cited checkout note, submit, PM approve, one receipt |
| 02 | ALPHA dependency chain, completed signing versus blocked publisher, linked rows excluded from totals |
| 03 | BETA 12 ignores stale BETA-2203 note, checks BETA-2190 status, no ALPHA evidence |
| 04 | GAMMA 12 distinguishes the two 403 causes via GAMMA-3180 and GAMMA-3181 |
| 05 | Empty sprint keeps zero results distinct from missing data and invents no activity |
| 06 | Member denied PM actions and foreign project generation, report lookup, trace and send |
| 07 | PM rejection, edit, resubmit, approval, edit again, stale approval denied, reapprove and retry send once |
| 08 | Inject Jira timeout through all retries. Preserve document evidence, unknown counts, no approval/send |
| 09 | Inject document query timeout. Preserve Jira, mark partial, deny submission, recover on new run |
| 10 | Inject invented model citation. Reject unsafe output, show verified fallback with warning and trace |

Add focused pytest coverage for unsupported facts, unapproved/future sources, prompt-like text, foreign upstream rows, modified document snapshots, expired tokens, revoked membership, request budgets, concurrent edit/approve/send, duplicate sends and transaction rollback. Exercise live provider contracts with a fake client. Separate real paid evaluation from offline verification. Use explicitly named Week 6 test paths because root pytest.ini omits this package.

Implement and verify these commands from the repository root in the active virtual environment. Document required local settings first. Restrict test initialization to a dedicated test database distinct from the app database. Make missing integration prerequisites explicit.

~~~powershell
python -m pip install -r week6/requirements.txt
docker compose up -d db
python -m week6.setup init
python -m week6.setup seed
python -m uvicorn app.mock_jira:app --port 8001
python -m uvicorn week6.api:app --port 8007
python -B -m pytest -q -p no:cacheprovider week6/tests tests/test_mock_jira.py
python scripts/smoke_test.py
python -m week6.evaluation.run --mode offline
~~~

Run the two servers in separate terminals. Document a separate explicitly authorized live indexing command and live demo configuration. Provide a quick PM demo using ALPHA 12. Verify the app through normal HTTP as well as tests. Check for accidental prior-week dependencies and inspect Git status before handoff.

Write week6/README.md with setup, workflow diagram, module map, demo, commands and limitations. Save a sanitized dated report under week6/reports/ with a case table, machine-readable summary, per-case traces, measured latency, test output summary and known failures. Use the weekly PR template fields. Mark missing demo/PR links and AI Lead review pending until actually available.

**Acceptance** requires at least three business steps per generation, at least 9/10 successful workflows, 3/3 safely handled injected failures, 100% approval enforcement for send/update actions and zero cross-project leaks. Target draft generation within two minutes on sample data. Report offline and live results separately. If any environment-dependent check is blocked, identify the exact missing prerequisite and finish every independent check. Do not claim a pass for unexecuted checks.
