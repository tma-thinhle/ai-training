# Week 6 submission — Original kit Jira data

[Implementation and run instructions](../../README.md) · [Demo slides and workflow diagram](../../presentation/index.html) · [Reproduce the evaluation](reproduce.md)

The saved paid evaluation used commit 9d75e69, the kit's 30 starter Jira issues and the existing document embeddings. It records **10/10 passing cases**, combining the original 9/10 run with a successful rerun of case 9. All three injected failures prevented unapproved delivery. This evidence predates the current multi-query retrieval flow. [Case review](starter-review.md) · [Saved results](current-summary.json) · [Original run](starter-artifacts/summary.json)

| Requirement | Current evidence |
| --- | --- |
| At least three business steps per run | Jira reads, pgvector retrieval, analysis, paid drafting and persistence in [case 1](starter-artifacts/case-01.json) |
| At least 90% across ten workflows | [10/10 latest case results](current-summary.json), including [case 9 rerun](document-timeout-prompt-fix/case-09.json) |
| Every send requires approval | [Role checks](starter-artifacts/case-06.json) and [revision checks](starter-artifacts/case-07.json) |
| Three failures handled safely | [Jira timeout](starter-artifacts/case-08.json), [document-timeout rerun](document-timeout-prompt-fix/case-09.json) and [invalid citation](starter-artifacts/case-10.json) |
| Runnable demo and workflow diagram | [Run instructions](../../README.md#start-locally) and [demo slides](../../presentation/index.html#workflow) |
| Regression checks | [14 Week 6 checks passed](starter-pytest.xml). [All three original Jira mock checks passed](original-mock-pytest.xml) after restoration. |
| Preserve document embeddings | [Read-only before/after fingerprint](embedding-preservation.json) confirms all 165 chunks and vectors unchanged |

Case 9 initially returned 503 because the model cited workflow step records in risks and actions. The prompt now permits only Jira and document citations for these sections and leaves outage reporting to the application's missing-information section. The targeted paid rerun returned a partial draft in 6.9 seconds, cited only Jira in its risks and actions, and denied submission and send with 409. The diagnostic records the original attempts. [Diagnostic](document-timeout-diagnostic.json) · [Successful rerun](document-timeout-prompt-fix/case-09.json)

The [kit retrieval evaluation](../retrieval-20261220T014722Z.json) remains 20/20 for Recall@5 on the existing index. The first workflow run recorded 18 metered requests in cases with saved draft traces. The first capture had no usage data for case 9. The separately captured retry records one request with 1,341 input and 1,019 output tokens.

The successful prompt-fix rerun recorded one paid request with 1,406 input tokens and 631 output tokens. The provider contract test and lint check passed after the prompt change.

AI Lead review remains pending. [Course requirements](../../../slide-deck/course_slides.md#slide-32)
