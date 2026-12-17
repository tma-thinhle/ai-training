# Long documents: challenging questions

Same ten sources; forty frozen answerable cases, including ten requiring two
same-project documents; three unrelated probes per strategy. Questions, reference
answers and evidence live in [one fixture](../../../../data/evaluation/long_challenge.json).
The original twenty-question fixture and first submission are unchanged.

```powershell
python -m week3.experiment --dataset long-documents --questions data/evaluation/long_challenge.json
```

All strategies used run.run_pipeline, 500-token maximum, 75-token overlap allowance,
top-five cosine retrieval, text-embedding-3-small/1536, frozen cutoff
0.6792535352285882, and gpt-6-luna responses. Each ingestion atomically replaced
the active index. Final index: 67 source-verified Luna chunks.

## Results

Full coverage of every labelled quote by the union of exact retrieved source
fragments; adjacent fragments can jointly cover a quote. Denominator: forty.

| Chunker | Chunks | Evidence @1 | @3 | @5 | Mean context tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Paragraph | 50 | 11/40 | 25/40 | 33/40 (82.5%) | 2225 |
| Library | 50 | 10/40 | 29/40 | 35/40 (87.5%) | 2444 |
| Luna | 67 | 12/40 | 27/40 | 31/40 (77.5%) | 1593 |

Single-document evidence@5: 30/30, 30/30, 27/30. Cross-document: 3/10, 5/10,
4/10. Every strategy retrieved all required document IDs for every question.
Every gold case could be covered by at most three appropriately selected source
chunks: missing evidence reflects passage selection, despite finding the source.
Cutoff removed no otherwise complete gold result. Context counts include overlap.

Library scored highest @5 with more context; Luna used less context and ten paid
boundary requests. This one small synthetic run does not establish a general winner.

## Interpretation and failures

- HARD-12 asks about access-lease, download and deletion clocks. Library found all
  labelled rules; paragraph missed lease/download rules; Luna missed deletion.
- HARD-32 paragraph returned `answer` while admitting credit-release evidence was
  missing. Action labels are not semantic answer-correctness scores.
- HARD-16 retrieves an equivalent timeout/denial rule from another labelled source
  section; HARD-20 library retrieves the carrier-acceptance requirement while missing
  a redundant statement about notices. Exact-reference coverage can undercount usable
  evidence. Labels remain frozen; no post-result tuning or automatic answer grading.
- All nine unrelated outcomes abstained. Cutoff alone rejected 3/3, 3/3, 2/3.
  All eighteen denied-project checks passed; no foreign chunks.
- Paragraph HARD-36 raised ValueError during response validation: 128/129 complete
  outcomes. Raw reports preserve this failure; no model retry. There were 121 response
  requests, ten boundary requests, forty query embeddings, zero document embeddings.

[analysis.json](analysis.json) independently rescores saved retrieval, preserving
retrieval evidence when response generation fails; [case-comparison.csv](case-comparison.csv)
contains each case. Raw comparison.json conservatively zeroed HARD-36 after the
response error, understating paragraph document/evidence recall. The table uses the
independent analysis; full-evidence counts are unchanged. Post-run code now records
the failing stage and preserves completed retrieval scores. Verification: 383 unit
tests passed; canonical fixture smoke PASS. No further paid calls for that reporting fix.

run.json records settings/input/code hashes; question-fixture.json is the frozen
input copy. Each readable strategy folder retains chunks, ingestion, verification,
retrieval, responses, citations, usage and summary artifacts. Generated answers and
source text are synthetic. Mentor assessment remains separate.
