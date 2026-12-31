# Week 4: grounded knowledge assistant

FastAPI + PostgreSQL/pgvector on EC2. JSON documents, one embedding model, no
Week 3 application imports. Requirements come from [slides 28–29 and Gate 2](../slide-deck/course_slides.md#slide-28)
and the [assignment](../assignments/W04_START_HERE.md).

| I want to… | Start here |
| --- | --- |
| Follow a question through `/ask` | [API](api.py) → [auth](auth.py) → [search](rag/search.py) → [prompt](rag/prompt.py) → [answer](rag/answer.py) |
| See how the baseline was graded | [Canonical review](reports/submission-for-week4/review.md) and [report index](reports/README.md) |
| Preview an evaluation case | `python -m week4.evaluation.run --case RAG-01` |
| Measure latency | `python -m week4.benchmark --case RAG-01 --samples 5` |

## Where files belong

| Location | Role |
| --- | --- |
| [api.py](api.py), [auth.py](auth.py), [accounts.py](accounts.py) | JSON APIs, bearer authorization and password accounts |
| [web/](web/) | Login/signup/Ask pages, shared CSS, browser scripts and page routes |
| [run.py](run.py), [admin.py](admin.py), [benchmark.py](benchmark.py) | Ingest and admin commands, plus the latency benchmark |
| [rag/](rag/README.md) | Retrieve passages, build the prompt, generate and cite an answer |
| [ingestion/](ingestion/README.md) | Load JSON, split text and update selected documents |
| [infra/](infra/) | PostgreSQL connection and schema, model client and embeddings, cost tracking and timers |
| [evaluation/](evaluation/README.md) | Run cases and prepare evidence for review |
| [reports/](reports/README.md) | Saved study and submission results |
| [tests/](tests/), [integration/](integration/README.md) | Offline tests and opt-in PostgreSQL checks |
| `docs/`, `.secrets/`, `runs/` | Local study notes, credentials and generated run output |

Week 4 inputs live in [data/week4/](../data/week4/). Course gold lives in
[data/evaluation/](../data/evaluation/).

## Run locally

Use the existing virtual environment from the repository root.

```powershell
python -m week4.run preview --project ALPHA
python -m week4.evaluation.run --case RAG-01
python -B -m pytest -q -p no:cacheprovider week4/tests
uvicorn week4.api:app --reload --port 8004
```

Open [Login](http://127.0.0.1:8004/login) or [Signup](http://127.0.0.1:8004/signup).
Signup selects an existing project and opens Ask. The token and account/project
information live in localStorage; passwords and messages are not saved there.
Ask shows the user/project and expandable citation passages. Refreshing clears
the visible chat; each question is sent independently. Logout revokes the current
token before clearing browser storage. The full document browser is a later step.

Frontend files are grouped as `web/pages/`, `web/static/css/` and
`web/static/js/`. `web/routes.py` serves HTML; `POST /login`, `/signup` and `/ask`
remain JSON APIs. No frontend build step or separate web server is needed.
Browser checks have their own [instructions](tests/web/README.md); pytest covers
page/asset serving and the existing API behavior.

The first two commands are offline plans. They make no database or model calls.
For a live question, have the EC2 database and tunnel available.
The separate [long-document benchmark](../data/week4/long/README.md) uses isolated
test projects, unchanged source text and forty existing harder questions.
Tests use fake providers; live SQL checks require the separate integration setup.
Starting the API does not enable model calls.

`DATABASE_URL` comes from the process environment or root `.env`; an explicitly
blank process setting fails. Keep credentials private. Trusted setup commands
are `python -m week4.run init-db` and `seed-demo`. They create/add data without a
reset; do not rerun setup as a substitute for checking existing data.

`python -m week4.run issue-token linh` saves the secret in an ignored
`.secrets/token-<id>.env` file. Only its location, hash and expiry are printed.
Default expiry is 6 hours (`--hours` accepts 1–24). Revoke with
`python -m week4.run revoke-token <printed-hash>`.

For an existing Week 4 database, run `python -m week4.run migrate-auth` once to
add the nullable `password_hash` column without resetting data. Fresh databases
include it in the initial schema. Existing accounts keep their tokens/memberships
and have no password until one is set; register a new account for the demo.

`GET /projects` returns the existing project IDs. `POST /signup` accepts
`user_id`, `password` (8–128 characters) and `project_id`; demo users choose their
own project. `POST /login` accepts `user_id` and `password`. Both return
`access_token`, `token_type`, `expires_at`, `user_id` and `project_ids`.
Passwords are stored as Argon2id hashes. `POST /logout` requires the bearer token
and revokes that session only. New signup/login tokens last six hours; already
issued tokens keep their saved expiry. `GET /login`, `/signup` and `/ask` serve
the corresponding pages.

`GET /me` resolves the bearer token. `POST /ask` accepts only `project_id` and
`question`; caller-supplied identity cannot grant access. Authentication fails
with 401, denied project access with 403, provider failures with 502, and disabled
or unavailable answering with 503. A failure is not successful abstention.
Use HTTPS when exposing bearer-authenticated routes.

Answering requires private `OPENAI_API_KEY`, `WEEK4_ANSWER_MODEL` (or the existing
`OPENAI_MODEL` fallback), and `WEEK4_ENABLE_MODEL_CALLS=1`. Process settings win;
an explicit blank answer model does not fall back. Enabling the API permits
requests to spend: it is not a whole-service spending cap. Keep it disabled until
calls are explicitly authorized. CLI execution approval and spending approval
are separate.

## Optional /ask reranker

Set `WEEK4_ENABLE_RERANKER=1` in the server environment or root `.env`.
Omit it or set `0` to use dense top 5. When enabled, the existing authorized SQL
query uses `LIMIT 10` once. Local MiniLM orders the candidates, and the first
five go into the prompt with their original passage metadata.

For the optional runtime, install `numpy onnxruntime tokenizers` and place
`onnx/model.onnx` (as `model.onnx`) and `tokenizer.json` from the
[pinned MiniLM revision](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a)
in `week4/runs/offline-minilm-l6-233902d/`. Override that folder with
`WEEK4_RERANKER_MODEL_DIR` if needed. The server validates both checksums and
loads the model on the first authorized, enabled request, then caches it in
the process. An enabled reranker that fails to load or score returns 503.

## Optional query rewriting

Set `WEEK4_ENABLE_QUERY_REWRITE=1` to rewrite the question before embedding.
Omit the flag or set `0` to embed the original question. The configured answer
model makes one additional bounded call using the question text. The original
question still goes to the reranker and answer model. SQL permissions and
the selected project use the authenticated request. A failed rewrite returns
502 before embedding.

## Measure /ask latency

```powershell
python -m week4.benchmark --case RAG-01 --samples 5
python -m week4.benchmark --case RAG-01 --samples 5 --execute
```

The first command previews the work. Execution uses the usual database/model setup
and a project-authorized `WEEK4_BEARER_TOKEN` in the process environment. It
repeats one canonical question through the real FastAPI route in the Python
process. Five requests can make up to ten billed provider calls, or fifteen
with query rewriting enabled. Each request
uses the usual cost log under `runs/api-*/`. The run measures application latency
with its configured database and provider connections. A deployed-client latency
test would also include the web server, network and any proxy.

| Stage | What the timer includes |
| --- | --- |
| `end_to_end` | The full in-process POST, including request handling and response construction |
| `access` | The API's token and project checks before and after model work |
| `retrieve` | Query rewriting if enabled, embedding, retrieval-side authorization, database work, hit validation and any reranking |
| `rewrite` | The bounded search-query rewrite call when enabled |
| `embed` | The embedding call and its local validation and cost logging |
| `search_sql` | Client-side execute/fetch of the evidence SQL, including the database round trip |
| `rerank` | Tokenization, local inference and selection of five chunks when enabled |
| `db_connect` | Sum of connection-open times for that request, including those inside access and retrieval |
| `prompt` | Building and token-counting the model input |
| `answer` | The answer step, including model latency when called and local response handling |

Each table row sorts its own completed samples. With 20 samples, p50 is the
10th fastest duration and p95 the 19th. With five samples, p95 is the slowest
observed duration. Use five to check the setup and treat the result as a small
sample. Request stage times overlap, and different requests can set p95 for each
stage, so read `end_to_end` directly. The table reports successful HTTP samples.
The run stops at the first HTTP failure, reports its status and exits nonzero.

## Request costs

Each ingestion/evaluation run saves `requests.jsonl`: one row per attempted
embedding or answer call, including failures. Rows contain IDs, model, reported
token counts, saved prices and estimated USD; they contain no prompts or secrets.
Run summaries/reports include totals. Each HTTP question saves its own ignored
`runs/api-<id>/requests.jsonl` and `cost_summary.json`; these files stay server-side.

[pricing.json](infra/pricing.json) holds the checked standard list rates. Refresh it
when prices/models change; existing rows retain their prices. Unknown models,
usage or unsupported service tiers remain unpriced, with a known subtotal and
an incomplete total. Missing cache details use an explicit zero-cache assumption.
Local vector reuse adds no paid row. Mock runs are labeled `mocked`; their costs
are hypothetical. Old packets without logs show `not_recorded`, not a zero bill.

Logging failure stops later work. Abrupt process termination can still lose an
in-flight record. These are estimates; confirm final charges with provider billing.
Cost tracking does not enable requests or grant spending approval.

## Current limits

Documents are current-state records, not a full version archive. JSON files load
in memory; ingestion is not a streaming bulk importer. Retrieval uses exact
cosine search. Matching a citation ID proves identity, not that its text supports
the claim. The API does not store conversation history.
