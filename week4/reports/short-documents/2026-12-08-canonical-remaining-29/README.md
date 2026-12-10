# Starter cases - remaining 29 real executions

Data: 15 starter documents and unchanged canonical gold.
Scope: RAG-02 through RAG-30; project-scoped PostgreSQL retrieval.
Models: text-embedding-3-small and gpt-6-luna; cached question vectors reused, no retries.

| Measurement | Result |
| --- | --- |
| Selected cases with execution evidence | 29/29 |
| Answerable cases returning answers | 23/23 |
| Unanswerable cases abstaining without claims | 4/4 |
| Unauthorized cases denied before model calls | 2/2 |
| Execution failures | 0 |
| Claim/citation pairs recorded | 55 |
| Answer correctness and citation support | Not graded in this snapshot |
| New embedding / answer requests | 7 / 27 |
| Provider-reported input / output tokens | 37,408 / 1,423 |
| Estimated cost | USD 0.003638435 |

Evidence:

- [Case evidence](artifacts/cases/) and [readable report](artifacts/report.md)
- [Execution settings](artifacts/run.json) and [database preflight](artifacts/preflight.json)
- [Request costs](artifacts/requests.jsonl)
- [Combined 30-case report](../../submission-for-week4/README.md)
