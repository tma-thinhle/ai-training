# Week 5 - offline verification

Historical record only. Current Week 5 is standalone; never connect it to Week 4.
Reference Week 4's logic only at the user's explicit request. Measurements below
do not verify the current architecture.

Data: existing repository tests, 20 unchanged canonical agent cases, nine generated
supplemental cases and 30 synthetic Jira issues.

Method: fake providers/database adapters and scripted selector; in-process mock Jira.

Measured: 910 tests passed, 17 skipped (16 PostgreSQL checks and one SDK integration
check); fixture smoke PASS. Week 4 preview produced five chunks with no database or
provider calls. Canonical scripted matches 20/20; denied calls blocked 3/3.
Supplemental scripted matches 9/9; denied calls blocked 2/2. Real model quality and
live SQL behavior are unmeasured. 194 fixture/historical evidence files are unchanged.

Cost: USD 0; zero paid requests.

[Detailed verification](artifacts/verification.json) ·
[Canonical evidence](../../starter-jira/2026-12-08-offline-canonical/README.md) ·
[Supplemental evidence](../../supplemental/2026-12-08-offline-natural-language/README.md)
