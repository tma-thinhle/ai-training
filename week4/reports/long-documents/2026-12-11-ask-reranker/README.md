# Optional /ask reranker verification

Compared two in-process HTTP requests for `LONG-NAT-04` against the same
synthetic project. PostgreSQL/pgvector ran real read-only evidence queries.
The enabled request used the local MiniLM ONNX model. The harness supplied a
synthetic token lookup, the saved query embedding and a scripted structured
answer. Token verification, project membership checks, prompt construction and
citation mapping used the application code. This verification made zero live
provider calls.

| Observation | Reranker off | Reranker on |
| --- | --- | --- |
| HTTP status | 200 | 200 |
| Evidence SQL calls | One with `LIMIT 5` | One with `LIMIT 10` |
| Candidates returned by PostgreSQL | 5 | 10 |
| Dense ranks in the five prompt sources | 1, 2, 3, 4, 5 | 1, 6, 5, 9, 2 |
| Required spans present in prompt | 1/2 | 2/2 |
| First citation maps to exact stored passage | Yes | Yes |

The enabled route recovered the rollback completion passage at dense rank 6.
Its prompt order matched the earlier offline reranker output for this question.
The single rerank stage took 1,126 ms on this machine. The timings in the
smoke artifact describe one request per mode with scripted provider replies.
The separate offline report covers all 40 questions.

## Evidence

- [Actual route observations and timings](artifacts/route-smoke.json)
- [Week 4 pytest output](artifacts/pytest.txt)
- [Route assertions for the toggle, SQL limit, source order and failure handling](../../../tests/test_api_ask.py)
- [40-case offline reranker comparison](../2026-12-11-natural-rerank/README.md)
- [Server settings and local model setup](../../../README.md#optional-ask-reranker)

`python -B scripts/smoke_test.py` also ended with `PASS`. The source documents,
canonical labels and previous ranking artifacts were retained.
