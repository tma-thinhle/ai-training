# Week 4 long-document fixtures

Derived from the existing ten [long documents](../../long-documents/manifest.json)
and forty [harder questions](../../evaluation/long_challenge.json). The originals
are unchanged. Document IDs, exact body text, question IDs/wording, reference
answers and evidence quotes are preserved. Only project and test-user metadata
are mapped for isolation. Runtime ingestion reads the single JSON format.

| Original project | Test project | Dedicated reader |
| --- | --- | --- |
| ALPHA | W4-LONG-ALPHA | w4-long-alpha |
| BETA | W4-LONG-BETA | w4-long-beta |
| GAMMA | W4-LONG-GAMMA | w4-long-gamma |

[documents.json](documents.json) has the same four fields as the short corpus.
[cases.json](cases.json) retains the source fixture checksum and expected grants.
The loader rejects derived labels/text that differ from the source projection.
No original project/user grants need changing.

This supplemental suite has 40 answerable cases, including ten requiring two
documents. Correctness uses all 40 cases, and citation support uses every actual
claim/source association. Human grading remains necessary. A separate diagnostic
checks whether the retrieved chunks jointly cover all 103 labeled source spans;
it does not establish answer quality, semantic support or exhaustive relevance.
There are no unknown, conflicting-document or unauthorized cases in this set.
Canonical 30/24/4/2 scores stay separate, with no canonical pass claim from this suite.

Prepare files and optionally validate/reuse saved question vectors offline:

```powershell
python -m week4.evaluation.long_data --saved-query-cache week3/cache/query_embeddings
python -m week4.run preview data/week4/long/documents.json --project W4-LONG-ALPHA
python -m week4.evaluation.run --suite long
```

The first command prints a new ignored `week4/runs/long-preparation-*/query_embeddings.json`
path. Later evaluation can use that path with `--query-cache`. Existing cached
vectors remain unchanged; exact text/model/dimensions are checked before reuse.
These commands perform no database operations or provider requests.

Trusted database setup is an explicit later step:

```powershell
python -m week4.run seed-long-tests
python -m week4.run ingest data/week4/long/documents.json --project W4-LONG-ALPHA --embedding-cache week3/cache/chunk_embeddings --cache-project ALPHA
```

Repeat ingestion with the corresponding BETA/GAMMA project and cache labels.
`--cache-project` chooses the original label in the trusted saved vector files;
it changes neither stored document scope nor reader permissions. Setup is additive.
Ingestion defaults to zero paid work and stops if required vectors are missing.
Provider execution needs a separately approved scope and explicit limits.

Keep actual run reports under `week4/reports/long-documents/<date>-<purpose>/`,
separate from the short-document submission evidence.

## Natural wording retrieval benchmark

[natural_questions.json](natural_questions.json) contains 40 English user-style
questions. Each key points to the original intent in `cases.json`. The runner
assigns the corresponding `LONG-NAT-*` ID and reuses the project, answer and
evidence spans from the original. This holds the requirements fixed while
varying phrasing. Keep this fixture fixed when comparing retrieval changes.

```powershell
python -m week4.evaluation.dense_baseline
```

The command previews one batch for any missing query vectors. Execution uses
`--execute` and an explicit `--max-input-tokens` cap for new embeddings.
Supply `--query-cache` to replay already saved natural query vectors, and
`--control-cache` to retrieve all 40 original questions with their saved
vectors in the same read-only database snapshot. The runner uses exact dense
search and records the top 20 candidates, with the top-five prefix scored as
the application's cutoff. The baseline measures labeled evidence coverage and
skips answer generation.
