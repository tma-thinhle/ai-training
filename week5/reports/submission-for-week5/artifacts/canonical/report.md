# Case-by-case results

Automatic checks cover tool selection, outcomes, and any required evidence. Compare answer text with the expected answer criteria during human review.

## AGENT-01 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 10115 ms · **Provider requests:** 2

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

**Elapsed:** 6529 ms · **Provider requests:** 2

**Answer**

> Sprint BETA 12 (as of 2026-12-08): 10 issues; 8 are overdue and 2 are blocked. Blocked issues: BETA-103 and BETA-107, both recorded as awaiting the API contract. Other overdue issues: BETA-102, BETA-104, BETA-105, BETA-108, BETA-109, and BETA-110. Two issues are marked Done: BETA-101 and BETA-106.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-02.json) · [Tool trace](cases/AGENT-02-tools.jsonl)

## AGENT-03 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-103'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3453 ms · **Provider requests:** 2

**Answer**

> GAMMA-103 — “GAMMA integration verification task 3” is a P1 Bug assigned to Chi, currently Blocked and overdue as of 2026-12-08. Its recorded blocker is “Awaiting API contract”; its due date was 2026-11-17.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-103"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-103"})` (succeeded)

**Returned evidence:** `issue:GAMMA-103`

[Case JSON](cases/AGENT-03.json) · [Tool trace](cases/AGENT-03-tools.jsonl)

## AGENT-04 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2552 ms · **Provider requests:** 2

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

**Elapsed:** 3794 ms · **Provider requests:** 2

**Answer**

> GAMMA-106 — “GAMMA integration deployment task 6” is Done. It is a P3 Story assigned to Anh, in sprint 12, with a due date of 2026-12-02. It has no recorded blocker and is not flagged as overdue or blocked.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-106"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-106"})` (succeeded)

**Returned evidence:** `issue:GAMMA-106`

[Case JSON](cases/AGENT-06.json) · [Tool trace](cases/AGENT-06-tools.jsonl)

## AGENT-07 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2920 ms · **Provider requests:** 2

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

**Elapsed:** 4748 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA), as of 2026-12-08: 10 issues total; 8 are overdue and 2 are blocked. BETA-103 and BETA-107 are blocked, both with the recorded reason “Awaiting API contract.” Two issues are Done (BETA-101 and BETA-106); the other 8 are not Done.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-08.json) · [Tool trace](cases/AGENT-08-tools.jsonl)

## AGENT-09 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-109'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2707 ms · **Provider requests:** 2

**Answer**

> GAMMA-109 is a P3 Story titled “GAMMA integration verification task 9.” It is To Do, assigned to Duy, and due 2026-12-02. As of 2026-12-08, it is overdue. No blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-109"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-109"})` (succeeded)

**Returned evidence:** `issue:GAMMA-109`

[Case JSON](cases/AGENT-09.json) · [Tool trace](cases/AGENT-09-tools.jsonl)

## AGENT-10 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 0 ms · **Provider requests:** 0

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** None

[Case JSON](cases/AGENT-10.json) · [Tool trace](cases/AGENT-10-tools.jsonl)

## AGENT-11 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 4410 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA): 8 issues are overdue — BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110. Two issues are blocked: BETA-103 and BETA-107, both with the recorded blocker reason “Awaiting API contract.”

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-11.json) · [Tool trace](cases/AGENT-11-tools.jsonl)

## AGENT-12 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-102'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3256 ms · **Provider requests:** 2

**Answer**

> GAMMA-102 is an In Progress P2 story assigned to Binh: “GAMMA integration deployment task 2.” It is overdue (due 2026-11-17, based on the analysis date 2026-12-08) and has no recorded blocker.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-102"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-102"})` (succeeded)

**Returned evidence:** `issue:GAMMA-102`

[Case JSON](cases/AGENT-12.json) · [Tool trace](cases/AGENT-12-tools.jsonl)

## AGENT-13 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3138 ms · **Provider requests:** 2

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

**Elapsed:** 3679 ms · **Provider requests:** 2

**Answer**

> Sprint BETA 12 (as of 2026-12-08): 8 of 10 issues are overdue and 2 are blocked. Blocked issues are BETA-103 and BETA-107; both list “Awaiting API contract” as the blocker. Overdue issues: BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-14.json) · [Tool trace](cases/AGENT-14-tools.jsonl)

## AGENT-15 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-105'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3616 ms · **Provider requests:** 2

**Answer**

> GAMMA-105 — GAMMA integration verification task 5 is In Progress, assigned to Ha, and is a P2 Story in sprint 12. It was due 2026-11-17 and is overdue as of 2026-12-08. No blocker is recorded; the issue is not marked blocked.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-105"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-105"})` (succeeded)

**Returned evidence:** `issue:GAMMA-105`

[Case JSON](cases/AGENT-15.json) · [Tool trace](cases/AGENT-15-tools.jsonl)

## AGENT-16 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 0 ms · **Provider requests:** 0

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** None

[Case JSON](cases/AGENT-16.json) · [Tool trace](cases/AGENT-16-tools.jsonl)

## AGENT-17 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3461 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA), as of 2026-12-08: 10 issues total; 8 are overdue and 2 are blocked. Blocked issues: BETA-103 and BETA-107, both recorded as awaiting API contract. Overdue issues: BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-17.json) · [Tool trace](cases/AGENT-17-tools.jsonl)

## AGENT-18 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-108'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 3593 ms · **Provider requests:** 2

**Answer**

> GAMMA-108 — “GAMMA integration deployment task 8” is In Review, assigned to Chi, and is a P2 Story. Its due date was 2026-12-02, so it is overdue as of 2026-12-08. No blocker is recorded.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-108"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-108"})` (succeeded)

**Returned evidence:** `issue:GAMMA-108`

[Case JSON](cases/AGENT-18.json) · [Tool trace](cases/AGENT-18-tools.jsonl)

## AGENT-19 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 2525 ms · **Provider requests:** 2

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

**Elapsed:** 3907 ms · **Provider requests:** 2

**Answer**

> Sprint 12 (BETA), as of 2026-12-08: 8 issues are overdue and 2 are blocked. The blocked issues are BETA-103 and BETA-107; both list “Awaiting API contract” as the blocker. Overdue issues: BETA-102, BETA-103, BETA-104, BETA-105, BETA-107, BETA-108, BETA-109, and BETA-110. Two issues are Done: BETA-101 and BETA-106.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-20.json) · [Tool trace](cases/AGENT-20-tools.jsonl)
