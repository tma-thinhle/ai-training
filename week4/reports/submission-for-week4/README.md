# Week 4 - canonical RAG evaluation

Data: 15 starter documents and 30 unchanged gold cases.
Execution: 29 new cases plus the saved RAG-01 pilot.
Models: text-embedding-3-small and gpt-6-luna.

| Measurement | Result |
| --- | --- |
| Cases with execution evidence | 30/30 |
| Answerable cases returning answers | 24/24 |
| Unanswerable cases abstaining without claims | 4/4 |
| Unauthorized cases denied before model calls | 2/2 |
| Execution failures | 0 |
| Claim/citation pairs recorded | 56 |
| Answer correctness and citation support | Not graded in this snapshot |
| Estimated total cost | USD 0.003799715 across 36 requests |

Evidence:

- [Gold-alignment review: 30/30 expected facts/behaviors match; canonical benchmark PASS](gold_alignment_review.md). This accepts the supplied gold names for documentation ownership and two reviewed paraphrases. Citation support retains the conservative 51/56 review. Full security-suite and formal Gate 2 acceptance remain separate.
- [Independent baseline review of all 30 outcomes and 56 claim–citation pairs](review.md)
- [Answers and source passages](artifacts/canonical/report.md)
- [Case provenance](artifacts/canonical/provenance.json)
- [Request costs](artifacts/canonical/requests.jsonl) and [cost summary](artifacts/canonical/cost_summary.json)
- [Input hashes, versions and scope](artifacts/submission_context.json)
