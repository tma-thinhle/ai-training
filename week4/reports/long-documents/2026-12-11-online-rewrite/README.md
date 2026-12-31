# Online query rewriting on the natural long-document suite

Ran the same 40 original user questions through `/ask` with real provider
calls, PostgreSQL/pgvector and local MiniLM. GPT-6 Luna produced one search
query per original question. The rewritten text went to
`text-embedding-3-small`. The original question went to the reranker and
answer model. Each request used dense top 10 and selected 5 after reranking.
The isolated project readers authenticated with real temporary bearer tokens.

| Evidence coverage | Original query baseline | Online rewrite |
| --- | ---: | ---: |
| Questions with all evidence in dense top 10 | 39/40 | 40/40 |
| Labeled spans in dense top 10 | 102/103 | 103/103 |
| Questions with all evidence after rerank top 5 | 35/40 | 33/40 |
| Labeled spans after rerank top 5 | 97/103 | 96/103 |

The comparison reuses the [dense candidate baseline](../2026-12-11-natural-dense/README.md)
and [dense reranker baseline](../2026-12-11-natural-rerank/README.md).
All live candidates were checked against their saved project, document version,
chunk identity, exact text and offsets. The comparison scores retrieval
evidence. It leaves semantic answer and citation grading to a review pass.

- **LONG-NAT-12**, 4/4 → 3/4. The 18-hour download-window span was in the rewritten dense results at rank 2 and dropped out of the final five.
- **LONG-NAT-14**, 3/3 → 2/3. The rollback completion conditions were also present at dense rank 2 and dropped after reranking.
- **LONG-NAT-36**, 0/2 → 1/2. Rewrite brought the archive identity passage into dense top 10 and rerank kept it first. The usage snapshot was in dense top 10 at rank 7 and fell outside the final five.

No previously incomplete case reached complete coverage. After one
targeted retry each for LONG-NAT-08 and LONG-NAT-12, all 40 requests
returned HTTP 200. The answer model returned 38 answers and 2 abstentions.
Both initial failures occurred at the 30-second rewrite timeout with no
provider request ID or usage recorded. Four temporary tokens, including the
retry token, were revoked and checked.

The rewrite stage took p50 **1.68 s** and p95 **2.83 s** on successful requests,
with up to three concurrent requests in the initial batch. There were 120
successful provider calls and two failed rewrite attempts. The known
list-rate estimate was **USD 0.025260960**, including **USD 0.0031499** for
successful rewrites. The two timeout attempts have unknown billing.

## Evidence and replay

- [Final paired coverage and timing](artifacts/recovery/summary.json)
- [Original run settings and input fingerprints](artifacts/run.json)
- [Initial summary with timeout outcomes](artifacts/summary.json)
- [Combined provider receipts, including retries](artifacts/recovery/requests.jsonl)
- [Example live rewrite and retrieved passages](artifacts/cases/LONG-NAT-36.json)
- [Week 4 verification output](artifacts/pytest.txt)

The [online runner](../../../evaluation/rewrite_online.py) previews the
request count by default. For another live run, use the usual `/ask` settings
with `WEEK4_ENABLE_MODEL_CALLS=1`, `WEEK4_ENABLE_RERANKER=1` and
`WEEK4_ENABLE_QUERY_REWRITE=1`. With `--execute`, the runner issues and
revokes credentials for the isolated actor fixture.

```powershell
python -m week4.evaluation.rewrite_online `
  --baseline week4/reports/long-documents/2026-12-11-natural-rerank/artifacts/results.json `
  --output week4/runs/rewrite-online-replay
```
