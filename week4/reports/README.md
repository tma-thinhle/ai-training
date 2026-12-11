# Week 4 reports

Start with the [canonical review](submission-for-week4/review.md) for the 30
course cases or the [long-document run](long-documents/2026-12-09-hard-40/README.md)
for the 40 harder questions. Each run has a README and its raw evidence in
`artifacts/`.

| Data / purpose | Reports |
| --- | --- |
| Starter kit: 15 documents, 30 canonical cases | [Combined 30-case evaluation](submission-for-week4/README.md) |
| Generated long documents: 10 documents, 40 harder questions | [Real long-document RAG run](long-documents/2026-12-09-hard-40/README.md) |
| Same long documents: 40 user-style rewrites, paired dense retrieval control | [Natural wording dense baseline](long-documents/2026-12-11-natural-dense/README.md) |
| Saved natural-wording rankings: offline MiniLM reranking, 10 candidates to 5 chunks | [Reranker comparison](long-documents/2026-12-11-natural-rerank/README.md) |
| Real `/ask` route: optional reranker off and on | [Route verification](long-documents/2026-12-11-ask-reranker/README.md) |
| Same 40 long-document questions: dense top 10 vs. BM25 hybrid top 10 | [Offline BM25 comparison](long-documents/2026-12-11-natural-bm25/README.md) |
| Same 40 questions: dense rerank vs. hybrid rerank, both 10 to 5 | [Hybrid reranker comparison](long-documents/2026-12-11-hybrid-rerank/README.md) |
| Same 40 questions: live query rewrite with dense top 10 and rerank top 5 | [Online query rewriting](long-documents/2026-12-11-online-rewrite/README.md) |
| Generated supplemental cases | [Negative-case mock packet](negative-cases/2026-12-08-mock-review-packet/README.md) |
| Canonical execution history | [Remaining 29 executions](short-documents/2026-12-08-canonical-remaining-29/README.md), [real UAT pilot](short-documents/2026-12-08-real-uat-pilot/README.md) |
| Starter document ingestion | [ALPHA](short-documents/2026-12-08-ingest-alpha/README.md), [BETA](short-documents/2026-12-08-ingest-beta/README.md), [GAMMA](short-documents/2026-12-08-ingest-gamma/README.md) |
| Mock reporting example on starter data | [Mock review example](short-documents/2026-12-08-mock-review-example/README.md) |

[Setup and run instructions](../README.md).
