# Retrieval relevance and abstention corpus

Dataset ID: `retrieval-abstention-v1`.

Twelve new synthetic documents for testing whether a retrieval system has enough
authorized evidence to answer, should abstain, or should ask for clarification.
This corpus is independent of the original fifteen documents and the long-document
chunking experiment. Its facts and policy values are deliberately different.

## Files to index

Use only the twelve source paths in [manifest.json](manifest.json). Do not index
this README, the manifest, questions, gold labels or evaluation notes. Do not mix
this corpus with earlier corpora: matching project names do not mean the policies
belong to the same experiment. Only the experiment runner changes database contents.

| Project | Sources | Content |
| --- | --- | --- |
| ALPHA | RA-A01, RA-A02 | Access policy and support-ticket ledger |
| ALPHA | RA-A03, RA-A04 | Current release policy, superseded rules and deployment observations |
| BETA | RA-B01, RA-B02 | Catalogue decision table and validation log |
| BETA | RA-B03, RA-B04 | Notification/address policy and incident records with conflicting timestamps |
| GAMMA | RA-G01, RA-G02 | Reservation rules, numerical charges, bookings and readiness checks |
| GAMMA | RA-G03, RA-G04 | Archive integrity/approval policy, restore records and unresolved configuration conflict |

The six Markdown and six TXT files use the extractor's existing supported formats.
They exercise prose, tables, identifiers, structured fields, dated events and
multi-document evidence. They do not test PDF/OCR extraction. Sources contain
multiple paragraphs; chunk boundaries and sizes are not gold labels.

## Evaluation

One file: [retrieval_abstention.json](../evaluation/retrieval_abstention.json).
Cases contain question, expected action, answer/reason and positive evidence quotes.
Quotes resolve to exact offsets after manifest hash validation. IDs are shuffled.

There are 30 answerable, 24 abstention and 6 clarification cases, split 30/30 for
calibration/held-out scenario groups. This compact replacement preserves the sixty
scenario types, with minimal sufficient quotes, frozen before retrieval.

Run `python -m week3.run test --dataset retrieval-abstention`: paragraph chunks
(500/75), active-index replacement without backup, project-filtered top-five
retrieval, shared frozen distance cutoff, and one grounded answer/abstain/clarify
model response when context remains. Calibration helpers are offline only; normal
runs use the saved fixed cutoff. Reports distinguish evidence coverage from model
decisions. Historical binary-cutoff results remain in week3/reports.

Only 14 chunks exist (ALPHA=5, BETA=4, GAMMA=5): ungated top-five retrieval returns
each entire project corpus. Evidence recall cannot establish retrieval quality.
Longer sources and related distractors are needed for chunking/ranking comparisons.

## Frozen context

The artificial benchmark reference time is **2026-12-03 19:00 UTC**. Interpret
"current" and "now" relative to that time, not the machine clock. Individual
records retain their own snapshot times. Later outcomes are unavailable unless
explicitly recorded. Policy requirements do not prove that an event occurred.

Everything is fictional, public training material. This is not mentor gold or a
hidden assessment. It prepares an experiment; it establishes no retrieval quality,
threshold effectiveness or chunker superiority. Fixture/runner verification:
375 unit tests passed. Actual run results are saved separately.
