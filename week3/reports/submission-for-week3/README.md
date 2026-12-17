# Week 3 submission — paragraph retrieval

AI scorer: start here. This is the current submission for [Week 3 / slides 26–27](../../../slide-deck/course_slides.md#slide-26).

- Dataset: the supplied 15 short documents and unchanged 20 gold queries.
- Method: paragraph chunking; shared ingestion and project-scoped retrieval flow.

| Required result | Observed | Evidence |
| --- | --- | --- |
| Documents indexed; deterministic metadata | 15/15 documents, 15 chunks; verified | [Verification](paragraph-chunking/verification.json) |
| Recall@5 ≥80% on supplied questions | **100% on 20 queries** | [Per-query evaluation](paragraph-chunking/retrieval.csv) |
| Project boundary | 6 denied-project checks; 0 foreign chunks | [Raw evaluation](paragraph-chunking/retrieval.json) |

Required code: [extraction/chunking](../../documents.py), [ingestion](../../ingest.py),
[scoped SQL](../../search.py), [API](../../api.py), [DB schema snapshot](artifacts/schema.sql).
Frozen inputs, settings and hashes: [artifacts/](artifacts/); machine summary: [submission.json](artifacts/submission.json).

## Reproduce

```powershell
python -m week3.experiment --dataset short-documents --strategies paragraph --output week3/reports/week3-recheck
uvicorn week3.api:app --host 127.0.0.1 --port 8003
```

Uses the configured EC2 PostgreSQL/pgvector tunnel and repository-root .env.
The first command replaces the active corpus; historical reports remain.

## Additional work — separate evidence

- Self-study: [document CRUD design discussion](../../docs/document-update-discussion.md) — current limitations and two proposed approaches; not implemented/benchmarked.
- Paragraph/library/Luna comparisons on [long documents](../long-documents/2026-12-03_102932_UTC/README.md) and [40 harder questions](../long-documents-challenging-questions/2026-12-03_120428_UTC/README.md).
- Shared [grounded RAG](../../rag.py): citations, abstention and cosine cutoff; [historical evaluation](../long-documents/2026-12-03_102932_UTC/README.md).
- Project B-tree and embedding HNSW indexes; [EXPLAIN benchmark](../index-benchmarks/long-documents-project-btree-hnsw/2026-12-03_113259_UTC/README.md).

## Checks and limits

- 385 unit tests, 10 live PostgreSQL/pgvector tests and fixture smoke passed: [checks.txt](artifacts/checks.txt).
- Raw evaluation includes 3 unrelated controls and optional RAG responses; only the original 20 queries determine Week 3 Recall@5.
- Optional RAG abstained on 3 ownership questions. Its output correctness is not the Week 3 retrieval score.
- Small, repetitive synthetic corpus; no general retrieval-quality claim.
- Presentation, demo/PR and AI Lead review remain separate.
