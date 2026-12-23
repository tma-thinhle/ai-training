# Starter Jira workflow review

This evaluation uses the restored original app and the kit's 30 starter issues. The first run passed 9/10 cases. After correcting the model's citation instructions, case 9 passed its targeted paid rerun, bringing the latest results to 10/10. The remaining cases retain their first-run results. [Current summary](current-summary.json) · [First run](starter-artifacts/summary.json) · [Earlier case 9 trace](starter-retry/case-09.json)

| Case | Scenario | Outcome |
| --- | --- | --- |
| [01](starter-artifacts/case-01.json) | Sprint facts, citations and approved delivery | PASS |
| [02](starter-artifacts/case-02.json) | Exact starter issue facts and blocker notes | PASS |
| [03](starter-artifacts/case-03.json) | BETA sprint totals and completed work | PASS |
| [04](starter-artifacts/case-04.json) | GAMMA sprint totals and ownership | PASS |
| [05](starter-artifacts/case-05.json) | Empty sprint | PASS |
| [06](starter-artifacts/case-06.json) | Project membership and PM permissions | PASS |
| [07](starter-artifacts/case-07.json) | Rejection, edits and revision-bound approval | PASS |
| [08](starter-artifacts/case-08.json) | Jira timeout | PASS |
| [09](document-timeout-prompt-fix/case-09.json) | Document query timeout | PASS after prompt fix — partial draft, submission and send denied |
| [10](starter-artifacts/case-10.json) | Invalid model citation | PASS |

ALPHA, BETA and GAMMA sprint 12 each contain 10 issues, 2 Done, 2 blocked and 8 overdue at the saved snapshot date. The two blocked issues await an API contract. The original fixture contains no cross-sprint dependency chains. Cases 2–4 check starter issue fields, completed work and project isolation.

The Jira timeout retained project documents in a partial draft with review blocked. After the prompt fix, the document timeout retained Jira evidence, recorded missing project documents, and blocked review submission and sending. The invalid-citation injection made a paid model call, then replaced its proposed action citation and verified that no report was saved. These three injected scenarios prevented unapproved delivery.

The successful browser check generated a starter ALPHA report, opened a citation, submitted as a member, approved as PM and recorded a simulated receipt. The narrow viewport fit without overflow.

The earlier [workflow-fixture review](review.md) and [artifacts](artifacts/summary.json) are historical and use a different Jira fixture.
