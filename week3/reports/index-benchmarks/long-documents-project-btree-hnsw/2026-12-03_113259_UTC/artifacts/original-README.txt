# Long documents — project B-tree and cosine HNSW benchmark

Command: `python -m week3.run explain --dataset long-documents`.
Dataset: ten long documents, 67 existing source-verified chunks, twenty fixed
questions and their cached query embeddings. One stored model:
text-embedding-3-small / 1536 dimensions. No data reset, re-embedding or model calls.

## Applied changes

- idx_chunks_project: B-tree on project_id, newly created and valid/ready.
- idx_chunks_embedding: HNSW on embedding vector_cosine_ops, already present;
  reused, not duplicated. Both indexes are now declared idempotently in schema.sql.
- Removed embedding_model from the search WHERE clause. Kept project authorization
  and returned-row model validation. Same-model existing rows required no cleanup.
- Inner query orders only by cosine distance and applies LIMIT 5, allowing HNSW.
  Outer ordering breaks ties by chunk_id within selected candidates. Equal-distance
  ties at the selection boundary and approximate candidate selection are not a
  guarantee of the globally identical five IDs on other workloads.
- Shared runtime enables transaction-local hnsw.iterative_scan=strict_order for
  filtered ANN retrieval; normal requests do not force any planner access path.

## Observed EXPLAIN ANALYZE results

Each variant: twenty questions, one warm-up pass, five measured passes = 100
measured samples. Values are PostgreSQL server execution time in milliseconds,
including EXPLAIN instrumentation, excluding SSH/network, embeddings and answers.

| Variant | Access path observed | Median ms | P95 ms | NN recall vs exact top 5 | Complete evidence |
| --- | --- | ---: | ---: | ---: | ---: |
| Original SQL, existing HNSW only | Seq Scan | 0.2435 | 0.332 | 100% | 20/20 |
| Revised SQL, forced sequential reference | Seq Scan | 0.2345 | 0.310 | 100% | 20/20 |
| Revised SQL, planner choice | idx_chunks_project | 0.2255 | 0.311 | 100% | 20/20 |
| Revised SQL, HNSW diagnostic | idx_chunks_embedding | 0.2465 | 0.346 | 100% | 20/20 |
| Revised SQL, project-index diagnostic | idx_chunks_project | 0.2265 | 0.354 | 100% | 20/20 |

Default planner used the project index for all twenty queries, with no Seq Scan.
HNSW was demonstrated by an explicitly forced diagnostic, not the default plan.
These small, warm, sequential observations do not establish a production speedup
or predict behavior with larger corpora/more selective project filters. The exact
reference isolates candidate quality; NN recall is not semantic answer correctness.

## Read one plan: LONG-RET-01 / ALPHA

Original SQL: Seq Scan emits 28 ALPHA rows and removes 39 other rows, then computes
the distance ordering/top five. The scan therefore examines all 67 rows.

Default revised SQL: Index Scan using idx_chunks_project reads the 28 ALPHA rows;
top-N distance sorting selects five, then outer tie ordering finishes the result.
The planner chose project filtering plus exact distance ranking on this workload.

HNSW diagnostic: Index Scan using idx_chunks_embedding supplies five candidates
with the project filter inside the candidate query, then outer ordering finishes.
Its Actual Rows=5 means rows emitted by the scan, not five vector comparisons or
five graph vertices visited.

Index sizes observed: project B-tree 16 KiB, cosine HNSW 544 KiB; both valid/ready.

## Artifacts and limits

- summary.csv: aggregate timings and candidate/evidence comparisons.
- benchmark.json: plans/buffers/settings, per-query repeated samples, index catalog
  before/after, source verification, query fingerprints and implementation hashes.
- query-before.sql / query-after.sql: original and current application SQL.

Diagnostic settings are transaction-local. JIT was disabled consistently to avoid
forced-plan cost penalties triggering compilation. Planner statistics refreshed
with ANALYZE. Variants run sequentially; cache/order effects remain. Long vector
constants are replaced with a placeholder in stored plans; structure and timings
are unchanged. Cached vectors are addressed by recorded query identity.

All variants returned authorized same-model chunks. Top-five IDs matched the exact
reference for every question; all required evidence remained available. Final
source/index verification passed: the same 67 chunks remain stored.

Validation: 368 unit tests, ten isolated DB integration tests, fixture smoke PASS.
Historical submission/run reports were preserved. No generated answer evaluation
or larger-scale load benchmark was performed in this index experiment.
