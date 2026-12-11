# Offline MiniLM reranking on the natural long-document suite

Ran the same 40 questions and [saved dense rankings](../2026-12-11-natural-dense/artifacts/rankings.json).
For each question, scored the first 10 dense chunks using
[MS MARCO MiniLM-L6-v2, ONNX FP32](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a)
on CPU and kept the best five. Both arms use the same 103 evidence labels.
The run reads local files and makes zero database, embedding or answer calls.

| Evidence coverage | Dense top 5 | Reranked top 5 |
| --- | ---: | ---: |
| Questions with all required spans | 32/40 | 35/40 |
| Individual spans covered | 94/103 | 97/103 |

| Case | Change in required spans | Evidence gained or lost |
| --- | ---: | --- |
| LONG-NAT-04 | 1/2 → 2/2 | Added the rollback completion checks from dense rank 6 |
| LONG-NAT-12 | 3/4 → 4/4 | Added the ordinary sign-in lease from dense rank 10 |
| LONG-NAT-16 | 1/2 → 2/2 | Added the passage distinguishing timeout from denial from dense rank 10 |
| LONG-NAT-24 | 1/2 → 2/2 | Added the distinct supplier snapshot requirement from dense rank 8 |
| LONG-NAT-40 | 2/3 → 3/3 | Added the rig fixture and workload image match from dense rank 8 |
| LONG-NAT-08 | 2/2 → 1/2 | Dropped the distinction between receipt of a replay batch and projection acknowledgement |
| LONG-NAT-15 | 2/2 → 1/2 | Dropped the required build digest and configuration revision |

LONG-NAT-20 and LONG-NAT-32 each exchanged one required span for another and
stayed incomplete. LONG-NAT-36 still needed evidence first covered at dense
rank 11, outside the supplied ten. This comparison measures evidence coverage
before generation.

## Added time

One warm-up batch preceded 40 measured batches of 10 on a local Intel CPU.
ONNX Runtime used four intra-op threads. Tokenization, model inference, sorting
and selecting five added **p50 1.68 s**, **p95 2.06 s**, and **66.68 s total**
across the 40 questions. Model loading took about 0.26 s and was timed separately.
Of 400 query–chunk pairs, 274 were truncated to MiniLM's 512-token input limit.
That limit applies to the relevance scorer. Selected source chunks retain their
full text.

## Reproduce

The [runner](../../../evaluation/rerank_offline.py) uses local `numpy`,
`onnxruntime` and `tokenizers`. Place the pinned model's `onnx/model.onnx`
and `tokenizer.json` together in a local directory. The run records the model,
tokenizer, questions and input rankings' SHA-256 fingerprints.

```powershell
python -m week4.evaluation.rerank_offline `
  --rankings week4/reports/long-documents/2026-12-11-natural-dense/artifacts/rankings.json `
  --model-dir week4/runs/offline-minilm-l6-233902d `
  --output week4/runs/rerank-offline-replay.json
```

[Per-case scores, timing and evidence coverage](artifacts/results.json)
