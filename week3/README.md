# Week 3 — semantic document search

**AI scorer: [current submission](reports/submission-for-week3/README.md).**
The paragraph run uses the supplied 15 short documents and unchanged 20 gold queries.
Its README contains the required results, code/schema links and recorded checks.
Requirements: [course slides 26–27](../slide-deck/course_slides.md#slide-26).

## Where to read

| File | Purpose |
| --- | --- |
| [Submission README](reports/submission-for-week3/README.md) | Current submission and results |
| [Report index](reports/README.md) | Earlier runs and additional experiments |
| [EC2 setup](docs/EC2_SETUP.md) | Database provisioning, tunnel and configuration |
| [Document-update discussion](docs/document-update-discussion.md) | Self-study proposals|


## Run from the repository root

Use the root virtual environment and .env. Process environment values override .env.
Runtime: local Python/FastAPI → SSH tunnel → EC2 PostgreSQL/pgvector.
Connection setup is in the EC2 guide; no local Docker/WSL is required for this setup.

```powershell
python -m week3.run plan --dataset short-documents --chunker paragraph
python -m week3.experiment --dataset short-documents --strategies paragraph
uvicorn week3.api:app --host 127.0.0.1 --port 8003
```

- `plan` inspects inputs/cache without database or model requests.
- The experiment command runs the shared flow and prints the main report README.
- Model requests use the configured OpenAI account; valid saved embeddings are reused.
- Each ingestion atomically replaces **all active chunks** after preparing vectors.
  Other saved reports remain. Per-document CRUD is not implemented.
- Reports use one main README, optional `*-chunking/` folders and `artifacts/`.
  `--output` names a new run folder; existing folders are not overwritten.

Additional experiments use the same flow:

```powershell
python -m week3.experiment --dataset long-documents
python -m week3.experiment --dataset long-documents --questions data/evaluation/long_challenge.json
python -m week3.run test --dataset retrieval-abstention --chunker paragraph
```

Datasets: `short-documents`, `long-documents`, `retrieval-abstention`.
Chunkers: `paragraph`, `library`, `llm`. `--questions` selects another compatible
question/answer/evidence fixture for the selected corpus.

`python -m week3.run init-db` initializes the schema and indexes.
`python -m week3.run explain --dataset short-documents` benchmarks existing data
using cached query vectors. Its dataset must match the currently stored corpus;
it does not regenerate chunks or model responses.

## Shared behavior and limits

- Flow: chunk → embed/index → verify → scoped retrieval → cutoff → grounded response → reports.
  `experiment.py` delegates each chunker to `run.run_pipeline`.
- `/search` returns passages and source metadata; `/ask` also generates a grounded response.
  These are POST routes; local API docs are at http://127.0.0.1:8003/docs.
- Trusted `SEARCH_ALLOWED_PROJECT` supplies server scope. Project filtering happens
  inside retrieval before top-five selection. This teaching mechanism is not production authentication.
- PostgreSQL has a project B-tree and cosine HNSW index; the planner chooses the access path.
  Retrieval/cutoff settings live in [search.py](search.py); similarity alone does not prove sufficient evidence.
- Chunk IDs encode source positions. Content-based embedding reuse is separate from identity.
  See the document-update discussion for limitations.
- Document recall, labelled-evidence coverage and response correctness are distinct.
  Current evaluation does not automatically grade semantic answer correctness.
- Synthetic fixtures; no OCR. The paragraph splitter rejects oversized individual paragraphs.

## Code map and verification

| Modules | Responsibility |
| --- | --- |
| run.py / experiment.py | Shared flow, dataset selection, comparisons and EXPLAIN |
| documents.py / chunking/ | Extraction, source spans and splitting |
| ingest.py / storage.py / verify.py | Embedding preparation, transactional replacement and stored-index checks |
| embeddings.py / search.py / rag.py / api.py | Embeddings, retrieval/cutoff, grounded response and HTTP |
| evaluate.py | Gold loading, scoring, query cache and reports |

```powershell
python -m pytest -q
python scripts/smoke_test.py
python -m pytest -q week3/integration_tests
```

Integration tests require the configured database/tunnel and use isolated schemas;
the default unit suite excludes them. Recorded submission checks are linked from
the submission README. Additional chunker/RAG/index experiments are separate evidence,
not claims of general quality or mentor acceptance.
