# W03 / F01 handoff

**AI scorer: [current Week 3 submission](../week3/reports/submission-for-week3/README.md).**
Fresh paragraph run; supplied 15 short documents and original 20 gold queries unchanged.

- Built: extraction/chunking, OpenAI embeddings, pgvector storage, metadata, project-scoped search and API.
- Results: 15/15 documents indexed and verified; Recall@5 **100%**; 6 denied-project checks; 0 foreign chunks.
- Required evidence: [raw evaluation](../week3/reports/submission-for-week3/paragraph-chunking/retrieval.json), [schema](../week3/reports/submission-for-week3/artifacts/schema.sql), [checks](../week3/reports/submission-for-week3/artifacts/checks.txt).
- Validation: 385 unit tests, 10 isolated live PostgreSQL/pgvector tests and fixture smoke passed.
- Code, reproducible command and input hashes: linked from the submission README.
- Additional work: three chunkers on longer documents and harder questions; shared cited RAG with abstention; project/vector indexes with EXPLAIN. Evidence is linked separately in the submission README.
- Limits: small synthetic retrieval benchmark; optional RAG abstained on three ownership questions. No claim of general answer correctness.
- Demo/PR and AI Lead review: pending.
- Next: presentation and instructor review of the current submission.
