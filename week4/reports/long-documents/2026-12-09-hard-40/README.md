# Long documents - 40 harder RAG cases

Data: ten generated supplemental documents and forty existing harder questions,
including ten two-document questions. All forty have reference answers.
Original text and labels are preserved under isolated `W4-LONG-*` test projects.

Method: real PostgreSQL/pgvector retrieval, paragraph chunks capped at 500 tokens,
top-5 cosine search, then grounded answers. Models: `text-embedding-3-small` and
`gpt-6-luna`. Reused 21 chunk vectors and all 40 question vectors; generated 29
new chunk vectors. No retries; answer output allowance was 1,024 tokens per call.

| Measurement | Result |
| --- | --- |
| Cases attempted | 40/40 |
| Responses returning answers | 38 |
| Responses abstaining | 1: LONG-HARD-12 |
| Incomplete responses | 1: LONG-HARD-32, used 1,024 output tokens |
| Cases retrieving every labeled evidence span | 33/40 |
| Individual labeled evidence spans retrieved | 95/103 |
| Primary reference document present in retrieval | 40/40 |
| Claim/citation pairs recorded | 125 |
| Answer correctness and citation support | Not graded in this snapshot |
| Foreign project-labeled passages/citations found | 0 |
| Additional read-only cross-dataset searches | 6 scoped reads, 6 access denials |
| Original short data and identities | Unchanged by before/after hashes |
| New embedding / answer requests | 10 / 40 |
| Provider-reported input / output tokens | 136,002 / 10,621 |
| Estimated new run cost | USD 0.021068960 |

Evidence:

- [Case comparison](artifacts/case_comparison.md) and [answers/source passages](artifacts/evaluation/report.md)
- [Retrieval observations and retained failures](artifacts/observations.json)
- [Request receipts](artifacts/requests.jsonl) and [cost breakdown](artifacts/cost_summary.json)
- [Short-data preservation and project-scope checks](artifacts/execution/scope_checks.json)
- [Before](artifacts/execution/short_data_before.json) and [after](artifacts/execution/short_data_after_test.json) fingerprints
- Ingestion: [ALPHA](artifacts/ingestion-alpha/summary.json), [BETA](artifacts/ingestion-beta/summary.json), [GAMMA](artifacts/ingestion-gamma/summary.json)
- [Execution settings](artifacts/evaluation/run.json), [preflight](artifacts/evaluation/preflight.json), [file provenance](artifacts/provenance.json)
