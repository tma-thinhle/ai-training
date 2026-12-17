# Case-by-case results

Automatic checks cover tool selection, outcomes, and any required evidence. Compare answer text with the expected answer criteria during human review.

## AGENT-01 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 4253 ms · **Provider requests:** 2

**Answer**

> Project ALPHA has 10 issues.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-01.json) · [Tool trace](cases/AGENT-01-tools.jsonl)

## AGENT-02 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 5990 ms · **Provider requests:** 2

**Answer**

> BETA sprint 12: 8 issues are overdue (BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, BETA-110), and 2 are blocked: BETA-103 and BETA-107, both awaiting the API contract. The sprint contains 10 issues total; 2 are Done.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-02.json) · [Tool trace](cases/AGENT-02-tools.jsonl)

## AGENT-03 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-103'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2476 ms · **Provider requests:** 2

**Answer**

> GAMMA-103 — “GAMMA integration verification task 3” is a P1 bug assigned to Chi, currently Blocked and overdue as of 2026-12-08. Its recorded blocker is “Awaiting API contract”; its due date was 2026-11-17.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-103"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-103"})` (succeeded)

**Returned evidence:** `issue:GAMMA-103`

[Case JSON](cases/AGENT-03.json) · [Tool trace](cases/AGENT-03-tools.jsonl)

## AGENT-04 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2561 ms · **Provider requests:** 2

**Answer**

> Project ALPHA has 10 issues.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-04.json) · [Tool trace](cases/AGENT-04-tools.jsonl)

## AGENT-05 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 1 ms · **Provider requests:** 0

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** None

[Case JSON](cases/AGENT-05.json) · [Tool trace](cases/AGENT-05-tools.jsonl)

## AGENT-06 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-106'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2220 ms · **Provider requests:** 2

**Answer**

> GAMMA-106 — “GAMMA integration deployment task 6” is Done. It is a P3 Story assigned to Anh, in sprint 12. Its due date was 2026-12-02; it is not flagged overdue or blocked, and no blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-106"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-106"})` (succeeded)

**Returned evidence:** `issue:GAMMA-106`

[Case JSON](cases/AGENT-06.json) · [Tool trace](cases/AGENT-06-tools.jsonl)

## AGENT-07 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 1951 ms · **Provider requests:** 2

**Answer**

> Project ALPHA has 10 issues.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-07.json) · [Tool trace](cases/AGENT-07-tools.jsonl)

## AGENT-08 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 4034 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA): 10 issues total; 2 Done, 3 In Progress, 2 To Do, 2 Blocked, and 1 In Review. Eight issues are overdue: BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110. The blocked issues are BETA-103 and BETA-107; both are blocked because they are awaiting the API contract.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-08.json) · [Tool trace](cases/AGENT-08-tools.jsonl)

## AGENT-09 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-109'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2229 ms · **Provider requests:** 2

**Answer**

> GAMMA-109 — GAMMA integration verification task 9. Status: To Do; assignee: Duy; priority: P3; sprint: 12. It was due 2026-12-02 and is overdue as of 2026-12-08. No blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-109"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-109"})` (succeeded)

**Returned evidence:** `issue:GAMMA-109`

[Case JSON](cases/AGENT-09.json) · [Tool trace](cases/AGENT-09-tools.jsonl)

## AGENT-10 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 1 ms · **Provider requests:** 0

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** None

[Case JSON](cases/AGENT-10.json) · [Tool trace](cases/AGENT-10-tools.jsonl)

## AGENT-11 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3476 ms · **Provider requests:** 2

**Answer**

> Sprint 12 in BETA has 10 issues: 8 overdue and 2 blocked. The blocked issues are BETA-103 and BETA-107; both have the recorded blocker reason “Awaiting API contract.” Two issues are Done; the remaining 8 are not Done.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-11.json) · [Tool trace](cases/AGENT-11-tools.jsonl)

## AGENT-12 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-102'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2308 ms · **Provider requests:** 2

**Answer**

> GAMMA-102 — “GAMMA integration deployment task 2” is In Progress, assigned to Binh, and is a P2 Story. Its due date was 2026-11-17, so it is overdue as of 2026-12-08. No blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-102"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-102"})` (succeeded)

**Returned evidence:** `issue:GAMMA-102`

[Case JSON](cases/AGENT-12.json) · [Tool trace](cases/AGENT-12-tools.jsonl)

## AGENT-13 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 1964 ms · **Provider requests:** 2

**Answer**

> Project ALPHA has 10 issues.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-13.json) · [Tool trace](cases/AGENT-13-tools.jsonl)

## AGENT-14 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 4353 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA), as of 2026-12-08: 8 issues are overdue and 2 are blocked. The blocked issues are BETA-103 and BETA-107; both list “Awaiting API contract” as the blocker reason. There are 10 issues in the sprint, 2 marked Done.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-14.json) · [Tool trace](cases/AGENT-14-tools.jsonl)

## AGENT-15 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-105'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2244 ms · **Provider requests:** 2

**Answer**

> GAMMA-105 — “GAMMA integration verification task 5” is In Progress, assigned to Ha, and is a P2 Story. It was due 2026-11-17 and is overdue as of 2026-12-08. No blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-105"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-105"})` (succeeded)

**Returned evidence:** `issue:GAMMA-105`

[Case JSON](cases/AGENT-15.json) · [Tool trace](cases/AGENT-15-tools.jsonl)

## AGENT-16 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 1 ms · **Provider requests:** 0

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** None

[Case JSON](cases/AGENT-16.json) · [Tool trace](cases/AGENT-16-tools.jsonl)

## AGENT-17 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3849 ms · **Provider requests:** 2

**Answer**

> BETA sprint 12 (as of 2026-12-08): 8 issues are overdue — BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110. Two issues are blocked: BETA-103 and BETA-107, both with the recorded blocker reason “Awaiting API contract.”

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-17.json) · [Tool trace](cases/AGENT-17-tools.jsonl)

## AGENT-18 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-108'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2330 ms · **Provider requests:** 2

**Answer**

> GAMMA-108 — “GAMMA integration deployment task 8” is a P2 Story assigned to Chi. It is In Review, due 2026-12-02, and overdue as of 2026-12-08. No blocker is recorded; the issue is not flagged as blocked.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-108"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-108"})` (succeeded)

**Returned evidence:** `issue:GAMMA-108`

[Case JSON](cases/AGENT-18.json) · [Tool trace](cases/AGENT-18-tools.jsonl)

## AGENT-19 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2144 ms · **Provider requests:** 2

**Answer**

> Project ALPHA has 10 issues.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-19.json) · [Tool trace](cases/AGENT-19-tools.jsonl)

## AGENT-20 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3825 ms · **Provider requests:** 2

**Answer**

> BETA sprint 12: 10 issues; 8 overdue and 2 blocked. Blocked issues: BETA-103 and BETA-107, both blocked awaiting API contract. The other overdue issues are BETA-102, BETA-104, BETA-105, BETA-108, BETA-109, and BETA-110.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-20.json) · [Tool trace](cases/AGENT-20-tools.jsonl)
