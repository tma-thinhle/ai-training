# Offline BM25 and dense hybrid on the natural long-document suite

Used the same 40 natural questions, 103 labeled evidence spans and
[saved dense rankings](../2026-12-11-natural-dense/artifacts/rankings.json).
The saved rankings cover all 50 chunks in the three isolated projects
(20 ALPHA, 15 BETA, 15 GAMMA). BM25 scored all saved chunks in the question's
project, including chunks outside dense top 10. The two compared outputs
both return ten chunks.

BM25 used lowercase words, kept hyphenated identifiers, and used `k1=1.2`,
`b=0.75` and the positive IDF formula from
[Lucene's BM25 specification](https://lucene.apache.org/core/9_12_1/core/org/apache/lucene/search/similarities/BM25Similarity.html).
It used whole chunk text and simple tokenization without stemming. Hybrid
uses equal-weight [reciprocal rank fusion](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking)
over the dense and BM25 top tens, with `k=60`, and takes the first ten fused
chunks. The union row measures coverage before trimming. Ranking ran offline
without database, provider, reranker or answer model calls.

| Candidates | Questions with all required spans | Required spans covered |
| --- | ---: | ---: |
| Dense top 10 | 39/40 | 102/103 |
| BM25 top 10 | 37/40 | 100/103 |
| Union before trimming | 40/40 | 103/103 |
| Hybrid top 10 | 40/40 | 103/103 |

**One question gained complete evidence and none lost it.** For
`LONG-NAT-36`, the user asks how to recover the original numbers and files
for an older experiment. Dense already found the closed usage snapshot in
`LONG-G02`, but ranked the `LONG-G03` passage about retaining the source seal
with released artifacts at 11. BM25 ranked that passage first. Fusion put it
at **rank 9**, alongside the usage snapshot at rank 6. This run measures the
availability of evidence in the ten candidates before selecting five.

## Reproduce

```powershell
python -m week4.evaluation.bm25_offline `
  --rankings week4/reports/long-documents/2026-12-11-natural-dense/artifacts/rankings.json `
  --output week4/runs/bm25-offline-replay.json
```

[Per-case ranks, evidence flags and input fingerprints](artifacts/results.json).
Verification checked each result against the same 40 questions, original
project-scoped source slices and exact evidence intervals. The fixture smoke
test returned `PASS`.
