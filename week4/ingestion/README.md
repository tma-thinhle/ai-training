# Document ingestion

Flow: JSON → chunks → keep matching chunk IDs → reuse/create vectors → save
one document with a version check. Other documents are preserved.

| Read in order | Purpose |
| --- | --- |
| [documents.py](documents.py) | Validate JSON and preserve exact text |
| [chunking.py](chunking.py) | Split text and retain character ranges |
| [update_plan.py](update_plan.py) | Decide which chunk occurrences to keep, add, move or remove |
| [pipeline.py](pipeline.py) | Connect the steps for one document |
| [storage.py](storage.py) | Read snapshots and save changes atomically |
| [saved_embeddings.py](saved_embeddings.py) | Validate compatible saved vector files |

`update_plan.py` makes decisions in memory. `pipeline.py` performs the ingestion
flow. The shared [embeddings.py](../infra/embeddings.py) handles database vector reuse
and bounded provider requests.

## Data and commands

[course_documents.json](../../data/week4/course_documents.json) copies all 15
starter documents without changing IDs, projects, titles or text. Each entry has
exactly four nonblank strings: `doc_id`, `project_id`, `title`, `body`. IDs are
unique. The [two-document demo](../../data/week4/documents.json) stays separate.

Run from the repository root:

```powershell
python -m week4.run preview --project ALPHA
python -m week4.run ingest --project ALPHA
python -m week4.run ingest --project ALPHA --embedding-cache week3/cache/chunk_embeddings
```

Preview is offline. Ingestion writes to the configured database; by default it
makes no provider calls and stops if vectors are missing. An optional JSON path
goes after `preview` or `ingest`. Only documents in the selected project change.

Default chunking is paragraph-first, at most 500 `cl100k_base` tokens, without
overlap. Oversized paragraphs split further while preserving exact text ranges.
Chunks with identical text share a vector but keep separate occurrence IDs.

Unchanged documents with unchanged metadata/settings are skipped. Matching chunks
keep IDs even when moved. Removed chunks belong only to the updated document.
The version check rejects a competing edit; existing vectors are never overwritten.
Each document commits separately. If one fails, earlier documents stay committed.
There is no automatic retry or unreferenced-vector cleanup.

The saved-vector adapter reads data, not Week 3 code. It checks exact-text
fingerprints, project, `text-embedding-3-small`, dimensions (1536) and vector values.
It supports `--cache-project ALPHA` when an isolated test project reuses trusted
cache files labeled ALPHA. The override changes only file lookup and metadata
validation; it grants no project access and changes no source records.
Invalid saved data fails instead of silently becoming paid work. Cache metadata
alone cannot independently prove which model originally produced a vector.

New embeddings additionally need explicit spending approval, `--allow-provider`,
`--max-new-texts N`, `--max-input-tokens N` and private provider settings.
Limits cover the whole selected file, start at zero and decrease between documents.
Requests have no retries; unknown usage stops later work. Token estimates are not
an exact bill, and CLI flags do not grant spending approval.

Temporary output goes to ignored `week4/runs/<id>/`: `input.json` records settings,
`documents.jsonl` records each result/failure, and `summary.json` records totals.
`requests.jsonl` records attempted embedding batches with document/project IDs,
reported usage, price snapshots and estimated USD. Cost totals are in the summary;
cache-only ingestion has zero new requests. See [request costs](../README.md#request-costs).
If a failed save had valid new vectors, `prepared_vectors.json` retains them.
Use the [report convention](../reports/README.md) to keep reviewed runs readable.

To regenerate the course JSON after an intentional source-fixture change, use
`python scripts/prepare_week4_documents.py`, then `python scripts/smoke_test.py`.
Do not change gold labels to improve scores.
