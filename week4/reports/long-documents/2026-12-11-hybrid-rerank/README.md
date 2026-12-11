# Offline hybrid top 10 followed by MiniLM reranking

Ran on the same 40 natural long-document questions and 103 labeled evidence
spans. The hybrid arm scored the
[saved dense + BM25 RRF candidates](../2026-12-11-natural-bm25/artifacts/results.json)
with the same MiniLM ONNX model, tokenizer and 512-token limit as the
[saved dense reranker](../2026-12-11-natural-rerank/artifacts/results.json).
Both arms score 10 candidates and keep 5 chunks. The comparison uses exact
source spans and runs locally without database or provider calls.

| Metric | Dense 10 → rerank 5 | Hybrid 10 → rerank 5 |
| --- | ---: | ---: |
| Questions with all evidence in the 10 candidates | 39/40 | 40/40 |
| Questions with all evidence in the final 5 | 35/40 | 32/40 |
| Labeled spans in the final 5 | 97/103 | 94/103 |

**LONG-NAT-36 improved from 0/2 to 1/2 spans and stayed incomplete.**
Fusion supplied the archive source identity passage from LONG-G03 at rank 9.
MiniLM brought it to rank 1. The LONG-G02 usage snapshot was at hybrid rank 6
and finished at rerank rank 9, outside the final five.

No new case reached complete coverage. Three previously complete cases lost
coverage.

| Case | Dense rerank → hybrid rerank | Evidence outside the new top five |
| --- | ---: | --- |
| LONG-NAT-12 | 4/4 → 3/4 | The 18-hour export download window fell to rank 6. |
| LONG-NAT-13 | 2/2 → 0/2 | One chunk containing both rollback trigger spans fell to rank 6. |
| LONG-NAT-14 | 3/3 → 2/3 | The rollback completion checks fell to rank 7. |

The hybrid candidate pool found every labeled span, but this version of the
reranker delivered fewer of them in the final five. Use the final-five numbers
when comparing the evidence available to the answer model.

The hybrid rerank stage took p50 **1.07 s** and p95 **1.36 s** on the local
four-thread CPU setup, excluding model loading. The dense timing was recorded
in an earlier run. These timings describe reranking only and do not measure
the end-to-end cost of hybrid search.

## Reproduce

```powershell
python -m week4.evaluation.rerank_offline `
  --rankings week4/reports/long-documents/2026-12-11-natural-dense/artifacts/rankings.json `
  --model-dir week4/runs/offline-minilm-l6-233902d `
  --hybrid-results week4/reports/long-documents/2026-12-11-natural-bm25/artifacts/results.json `
  --dense-rerank-baseline week4/reports/long-documents/2026-12-11-natural-rerank/artifacts/results.json `
  --output week4/runs/hybrid-rerank-replay.json
```

[Per-case candidate ranks, scores, span coverage and input hashes](artifacts/results.json).
Verification checked the 40 paired questions, all 400 scored candidate IDs
and both sets of final evidence spans. The fixture smoke check returned
`PASS`.
