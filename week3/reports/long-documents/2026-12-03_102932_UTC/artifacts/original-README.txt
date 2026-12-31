# Unified RAG run — 2026-12-03

Main flow: run.run_pipeline. experiment.py invokes it once per chunker.
Same ten sources, twenty positive questions, three unrelated controls, 500/75
token budgets, embedding model and cutoff. Active rows replaced per strategy.

| Chunker | Chunks | Complete evidence @1 / @3 / @5 | Answer decisions / positives | Cutoff rejects / unrelated | End-to-end abstentions / unrelated |
| --- | ---: | --- | ---: | ---: | ---: |
| paragraph | 50 | 65% / 100% / 100% | 20/20 | 3/3 | 3/3 |
| library | 50 | 40% / 90% / 100% | 20/20 | 3/3 | 3/3 |
| llm | 67 | 60% / 95% / 100% | 20/20 | 2/3 | 3/3 |

Cutoff: retain each ranked chunk at cosine distance <= 0.6792535352285882.
Origin: calibration-F1 maximum in the earlier twelve-document run, excluding its
scope control; 15/15 calibration positives retained, F1 0.7317073171. Frozen and
unchanged during this run. Not a probability, universal threshold or evidence guarantee.

Luna's Canary Islands query matched a software-canary chunk at 0.6756543507427611,
passing the cutoff. The response model correctly abstained because that passage
does not establish a geographic capital. Other unrelated controls were rejected
before response generation. No threshold adjustment was made after these results.

API POST /search uses the same retrieval/cutoff; POST /ask also uses rag.respond.
One structured model call produces answer/abstain/clarify, message and citations
when context exists. Empty context returns a fixed abstention with no model call.
Source membership is validated; this does not prove every claim follows from it.

All 69 queries completed without operational errors. Six denied-project probes
passed per strategy, zero foreign chunks returned. All pre/post index checks
matched. final-index.json confirms the final Luna index has 67 chunks and no extras.
397 unit tests passed; fixture smoke PASS. Original submission retained; no backup.

Read comparison.csv/comparison.json for aggregates; each strategy folder contains
chunks.json, ingestion.json, verification.json, retrieval.json, retrieval.csv and
summary.json. retrieval.json records raw candidates, filtered chunks, model
decisions/messages/citations and usage; run.json records input/code fingerprints.
audit.json records artifact checks and the cutoff-versus-evidence distinction.

Actual usage: five new document embeddings (1,342 returned prompt tokens), zero
query embeddings (69 cache hits), 61 grounded-response calls (151,452 input /
5,369 output tokens), ten Luna chunk-boundary calls (28,612 input / 1,662 output).
One cache-backed sequential run per method; no controlled latency benchmark.

Decision labels and evidence coverage passed on these cases. Generated answer
correctness is not independently automatically graded. Twenty positives and three
obvious/lexical-collision negatives do not validate missing-fact, conflict or
ambiguity behavior generally. No claim of universal chunker superiority.
