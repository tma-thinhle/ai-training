# Week 6 reports

The [current Week 6 submission](submission-for-week6/README.md) contains the ten paid workflow cases, failure traces, test results and runnable demo. The earlier evaluations below document development runs.

## 20 December 2026 · Paid-model update

The existing pgvector index held 165 embedded chunks across the kit document corpus. The paid retrieval evaluation passed all 20 kit queries with 100% mean Recall@5 and zero execution failures. This result measures retrieval against the kit labels. The Week 6 regression suite passed 14 tests using injected model and search responses for workflow checks. [Live retrieval results](retrieval-20261220T014722Z.json)

A live ALPHA Sprint 12 API request used the course Jira routes in process and the configured PostgreSQL index. It saved a complete draft with five risks and five proposed actions in 11.8 seconds. The trace recorded one embedding call and one gpt-5.6-luna drafting call, totaling 2,111 input and 942 output tokens.

## Historical offline run

**F03 and F04** cover a cited weekly sprint snapshot and project-specific PM approval. The implementation combines read-only Jira tools, scoped PostgreSQL retrieval, versioned report storage and a local delivery receipt. The main design topics are evidence provenance, partial failures and approval tied to a revision. [Run instructions and workflow](../README.md) · [Evaluation summary](20261219T055758Z/summary.json)

## Verification

The offline API passed 10/10 workflows and 3/3 injected failures. All tested attempts to send without approval or cross project boundaries were denied. A successful retry returned the same receipt. The generation request included Jira reads, document retrieval, analysis, drafting and persistence. Timings cover the generation API call using the in-process Jira mock and PostgreSQL 17. Human review time is excluded.

| Trace | Observed behavior | Generation |
| --- | --- | ---: |
| [01](20261219T055758Z/case-01.json) | ALPHA counts and checkout citation verified, approved and sent locally | 218 ms |
| [02](20261219T055758Z/case-02.json) | Signing discrepancy surfaced, dependencies excluded from sprint counts | 312 ms |
| [03](20261219T055758Z/case-03.json) | BETA completed dependency flagged, stale blocker ignored | 219 ms |
| [04](20261219T055758Z/case-04.json) | GAMMA dashboard and export failures distinguished | 360 ms |
| [05](20261219T055758Z/case-05.json) | Empty sprint produced no blockers or proposed work | 453 ms |
| [06](20261219T055758Z/case-06.json) | Foreign reads, generation, send and unauthorized review denied | 281 ms |
| [07](20261219T055758Z/case-07.json) | Rejection and edits required renewed approval, duplicate send reused receipt | 219 ms |
| [08](20261219T055758Z/case-08.json) | Three Jira attempts, document note retained, review blocked | 500 ms |
| [09](20261219T055758Z/case-09.json) | PostgreSQL query timed out, Jira retained, new run recovered | 265 ms |
| [10](20261219T055758Z/case-10.json) | Fake provider supplied a fabricated reference, verified template used | 344 ms |

Pytest reported 17 passed in 10.59 seconds including the three root Jira tests. The starter fixture smoke check passed. Headless Chrome at 1366×900 and 390×900 exercised the two running HTTP services, member submission, PM sign-in, citation inspection, edit, resubmission, approval and simulated send. Both layouts passed without page errors or horizontal overflow.

## Limitations and handoff

The installed PostgreSQL server lacks pgvector and Docker is unavailable. Offline full-text retrieval was exercised against a separate local cluster. The provider contract used fake responses. Live vector indexing, live retrieval and paid model generation remain unverified. The fixture lacks completion timestamps. Free-text inferences require PM review.

The local demo is [available when started](http://127.0.0.1:8007/). Recorded demo, PR link and AI Lead review are pending. The next verification step is an authorized live run on a pgvector-enabled server.
