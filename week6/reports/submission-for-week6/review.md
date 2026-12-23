# Week 6 case-by-case review

The paid run used gpt-6-luna, the existing pgvector index, and the Week 6 read-only Jira service over local HTTP. Each case JSON contains its API outcomes and available trace, draft, cited evidence and review history. The [summary](artifacts/summary.json) records fixture hashes, elapsed times and returned usage.

| Case | Expected and observed outcome | Time |
| --- | --- | ---: |
| [01 · ALPHA draft and delivery](artifacts/case-01.json) | The draft reported 8 issues, 1 done, 4 blocked and 3 overdue. It cited Jira and kit documents. Send returned 409 before approval and recorded a receipt after member submission and PM approval. | 7.66 s |
| [02 · ALPHA dependencies](artifacts/case-02.json) | The publisher stayed blocked while the linked signing ticket was Done. The draft raised the discrepancy and excluded linked issues from sprint totals. | 7.08 s |
| [03 · BETA stale blocker](artifacts/case-03.json) | The dependent account task was Done. The model recommended verifying actual account availability. The stale blocker on the completed template issue did not count. | 5.59 s |
| [04 · GAMMA access](artifacts/case-04.json) | Jira evidence distinguished the dashboard's group mapping from the export service account's expired credential. The model proposed following up on both. | 5.34 s |
| [05 · Empty sprint](artifacts/case-05.json) | There were no Jira issues or blockers. The model cited a project document for a general identity-service risk and recovery suggestion. | 4.22 s |
| [06 · Project and role scope](artifacts/case-06.json) | A foreign actor could neither generate nor open the ALPHA report or trace. A member could submit but could neither approve nor reject it. Unapproved send was denied. | 5.55 s |
| [07 · Revision lifecycle](artifacts/case-07.json) | The PM rejected revision 1, approved revision 2, then edited it. Both the stale approval and send on the new unapproved revision were denied. Approval of revision 3 enabled one receipt, which the retry reused. | 6.77 s |
| [08 · Jira timeout](artifacts/case-08.json) | Two retries ended in failure. The draft retained approved documents, marked sprint counts unknown and blocked submission and send. | 4.47 s |
| [09 · Document timeout](artifacts/case-09.json) | PostgreSQL canceled the injected query. The model drafted from available Jira records, with project context marked unknown. Submission and send were blocked. | 6.36 s |
| [10 · Invalid model citation](artifacts/case-10.json) | The runner injected an unsupported reference into a paid model response. Validation rejected the draft, recorded the rejection in the trace and created no report or receipt. | 6.16 s |

Two qualifications surfaced in prose review. Case 5 proposed a general project action for an empty sprint, with citations to the project risk. Case 7 described the signing prerequisite as resolved. Jira marks the signing ticket Done while the publisher still references it, so the reviewer should verify the actual publication blocker. The immutable gap records that discrepancy. [Empty sprint](artifacts/case-05.json) · [Revision case](artifacts/case-07.json)
