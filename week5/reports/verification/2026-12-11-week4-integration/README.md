# Week 5 - integration with current Week 4

Data: latest Week 4 application at 36fac18, 30 unchanged starter Jira issues,
20 canonical agent cases and nine separately generated supplemental cases.

Method: offline pytest with fake providers/database adapters; installed Agents SDK
0.18.3 and OpenAI 2.54.0 over fake model/local HTTP responses. No live model or SQL.

Results: baseline 885 passed/16 live-SQL skipped; integrated 990 passed/16 live-SQL
skipped. Three SDK model/HTTP checks passed. Fixture smoke, dependency and diff
checks passed. Scripted canonical matches 20/20, unauthorized blocked 3/3;
supplemental matches 9/9, unauthorized blocked 2/2. Model quality is unmeasured.

Existing local edits, current Week 4 foundation and historical evidence were
preserved. Week 4 API changes only add the Jira router registration.

Cost: USD 0; zero paid requests.

[Detailed verification](artifacts/verification.json) · [Pytest evidence](artifacts/pytest.xml) ·
[Canonical run](../../starter-jira/2026-12-11-integrated-canonical/README.md) ·
[Supplemental run](../../supplemental/2026-12-11-integrated-natural-language/README.md)
