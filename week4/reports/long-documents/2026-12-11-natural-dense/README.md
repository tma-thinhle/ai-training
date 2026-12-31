# Dense retrieval baseline on natural long-document questions

Ran 40 new user-style questions and their 40 original counterparts against the
same ten long documents in a read-only PostgreSQL snapshot. The
[natural question fixture](../../../../data/week4/long/natural_questions.json)
varies wording while preserving the intent, project, reference answer and
required evidence of each pair. The source corpus and gold files were preserved.

The runner used the existing authorized exact cosine search and
`text-embedding-3-small`. It saved the top 20 ranked chunks and scored their
top-five prefix at the application cutoff. It used one embedding batch for the
new wording and saved vectors for the control. Gold was used to score fetched
chunks. This run measures labeled evidence coverage without answer generation.

## Results

| Metric | Original wording | Natural wording |
| --- | ---: | ---: |
| Primary document present in top 5 | 40/40 | 40/40 |
| All required passages in top 5 | 33/40 (82.5%) | 32/40 (80.0%) |
| Individual required passages in top 5 | 95/103 (92.2%) | 94/103 (91.3%) |
| Single-document cases with all passages in top 5 | 30/30 | 30/30 |
| Two-document cases with all passages in top 5 | 3/10 | 2/10 |
| All required passages in top 10 | 40/40 | 39/40 |
| All required passages in top 20 | 40/40 | 40/40 |

The control reproduced the December 9 top-five span counts for all 40 cases.
Natural wording moved one case from complete to incomplete, with seven cases
remaining incomplete under both phrasings. Some cases retained the same number
of spans while the missing evidence changed. A document hit can leave part of a
question unsupported.

| Natural case | Top-5 spans | First prefix with all spans | Observation |
| --- | ---: | ---: | --- |
| LONG-NAT-04 | 1/2 | 6 | Rollback completion evidence fell from rank 4 to 6. Temporary permission evidence stayed in context. |
| LONG-NAT-12 | 3/4 | 10 | The export deadlines were retrieved. The ordinary sign-in lifetime landed at rank 10. |
| LONG-NAT-16 | 1/2 | 10 | The shorter list missed the release test's timeout-versus-denial rule. The old query missed the recovery checks instead. |
| LONG-NAT-20 | 3/4 | 6 | The approval notice appeared in context, while the carrier acceptance reference fell from rank 5 to 6. |
| LONG-NAT-24 | 1/2 | 8 | The supplier snapshot independence rule stayed at rank 8. |
| LONG-NAT-32 | 1/2 | 8 | The credit reconciliation rule moved from rank 7 to 8. |
| LONG-NAT-36 | 0/2 | 11 | The closed usage snapshot appeared at rank 6 and the archive source identity at rank 11. |
| LONG-NAT-40 | 2/3 | 8 | The rig's matching fixture and workload-image rule moved from rank 6 to 8. |

The nine missing natural-question passages were complete by ranks 6 through 11.
This gives a direct way to test a reranker. Compare evidence in the final five
against the current 32/40, and record candidate coverage separately to see what
rewrite or BM25 adds. A 10-candidate input still excludes one labeled passage in
this run. Scope these observations to the paired questions and current corpus.

## Reuse the baseline

- [Run settings and fingerprints](artifacts/run.json)
- [Per-case ranks and exact passages](artifacts/rankings.json)
- [Per-span grades and aggregate metrics](artifacts/summary.json)
- [Saved natural question vectors](artifacts/query_embeddings.json)
- [Embedding receipt](artifacts/requests.jsonl) and [cost summary](artifacts/cost_summary.json)

Replay from the repository root with the DB available. Both caches are supplied,
so replay uses zero provider requests.

```powershell
python -m week4.evaluation.dense_baseline --execute `
  --query-cache week4/reports/long-documents/2026-12-11-natural-dense/artifacts/query_embeddings.json `
  --control-cache week4/reports/long-documents/2026-12-09-hard-40/artifacts/evaluation/query_embeddings.json
```

The successful run embedded 40 questions using 1,951 billed input tokens and an
estimated USD 0.00003902. The [first attempt](failed-attempt/requests.jsonl)
encountered a provider connection error and recorded neither a provider request
ID nor token usage. The cost above covers the successful batch.
