# Long-document comparison — 2026-12-03

Start with comparison.csv or comparison.json. analysis.json records derived rank
diagnostics, aggregate model usage and interpretation. run.json records settings,
source/question/code fingerprints. Frozen manifest/questions are copied here.

| Strategy folder | Chunks | Complete evidence in top 5 | Mean evidence completion rank |
| --- | ---: | ---: | ---: |
| paragraph-chunking | 50 | 20/20 | 1.70 |
| library-chunking | 50 | 20/20 | 2.05 |
| llm-chunking | 66 | 20/20 | 1.60 |

Completion rank = earliest retrieved prefix containing every required span;
lower is earlier. All twenty queries completed here; generally inspect coverage
before comparing this mean. Document Recall@5/MRR@5 and evidence recall are 1.0
for every strategy. Six denied-scope checks passed per strategy, zero reported
scope violations. Every index matched its prepared chunks.

Per strategy: chunks.json → ingestion.json → verification.json → retrieval.json
and retrieval.csv → summary.json. JSON includes exact ranked source text/spans,
reference evidence and matching chunk ranks; CSV provides one row per question.

Same ten documents, twenty questions, embedding model/dimensions, top-five SQL,
500-token maximum and 75-token overlap allowance. Boundary rules differ; actual
chunk sizes/overlap differ. Paragraph packs whole paragraphs, library packs word
units using LangChain, Luna chooses topic groups of paragraphs without rewriting.

Cleanup committed 15→50→50→66 rows. No backup; no prior-strategy candidates were
mixed into retrieval. The last active index is Luna; final-index.json verifies
all 66 rows with no unexpected rows. Sources and preserved submission untouched.

Usage: 165 document + 20 query embedding requests, 66,142 returned prompt tokens;
one document-vector cache hit and forty query-vector cache hits. Luna: ten boundary
requests, 28,612 input / 1,649 output tokens. Usage is not a billing statement.

Interpretation: all methods find all evidence at five on this fixture. Luna's
slightly earlier evidence completion in one run does not establish superiority;
it adds requests and chunks. Paragraph is sufficient here. Synthetic questions,
authored labels, one run each, and cache/order effects limit generalization.
