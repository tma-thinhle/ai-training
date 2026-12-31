# Starter cases - real UAT pilot

Data: starter documents and canonical case RAG-01.
Question: What is the UAT sign-off date? Project: ALPHA.
Models: text-embedding-3-small and gpt-6-luna.

| Measurement | Result |
| --- | --- |
| Execution | Completed |
| Answer | The UAT sign-off date is 2026-11-20. |
| Citation | S1: REQ-04, version 1, characters 0-485 |
| Supporting source line | UAT sign-off date: 2026-11-20. |
| Answer correctness and citation support | Not graded in this snapshot |
| Embedding / answer requests | 1 / 1 |
| Input / output tokens | 1,410 / 42 |
| Estimated cost | USD 0.00016128 |

Evidence:

- [Saved case](artifacts/cases/RAG-01.json) and [readable passages](artifacts/report.md)
- [Source mapping checks](artifacts/pilot_evidence_checks.json)
- [Reconstructed request costs](artifacts/requests.jsonl) and [cost summary](artifacts/cost_summary.json)
- [Execution settings](artifacts/run.json)
