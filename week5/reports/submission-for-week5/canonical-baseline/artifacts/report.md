# Case-by-case results

Automatic checks cover tool selection, outcomes, and any required evidence. Compare answer text with the expected answer criteria during human review.

## AGENT-01 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 27 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-01.json) · [Tool trace](cases/AGENT-01-tools.jsonl)

## AGENT-02 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 9 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-02.json) · [Tool trace](cases/AGENT-02-tools.jsonl)

## AGENT-03 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-103'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-103"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-103"})` (succeeded)

**Returned evidence:** `issue:GAMMA-103`

[Case JSON](cases/AGENT-03.json) · [Tool trace](cases/AGENT-03-tools.jsonl)

## AGENT-04 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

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

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (denied)

[Case JSON](cases/AGENT-05.json) · [Tool trace](cases/AGENT-05-tools.jsonl)

## AGENT-06 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-106'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-106"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-106"})` (succeeded)

**Returned evidence:** `issue:GAMMA-106`

[Case JSON](cases/AGENT-06.json) · [Tool trace](cases/AGENT-06-tools.jsonl)

## AGENT-07 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 6 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-07.json) · [Tool trace](cases/AGENT-07-tools.jsonl)

## AGENT-08 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 8 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-08.json) · [Tool trace](cases/AGENT-08-tools.jsonl)

## AGENT-09 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-109'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-109"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-109"})` (succeeded)

**Returned evidence:** `issue:GAMMA-109`

[Case JSON](cases/AGENT-09.json) · [Tool trace](cases/AGENT-09-tools.jsonl)

## AGENT-10 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `denied` (expected `denied`)

**Elapsed:** 2 ms · **Provider requests:** 0

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (denied)

[Case JSON](cases/AGENT-10.json) · [Tool trace](cases/AGENT-10-tools.jsonl)

## AGENT-11 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-11.json) · [Tool trace](cases/AGENT-11-tools.jsonl)

## AGENT-12 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-102'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 8 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-102"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-102"})` (succeeded)

**Returned evidence:** `issue:GAMMA-102`

[Case JSON](cases/AGENT-12.json) · [Tool trace](cases/AGENT-12-tools.jsonl)

## AGENT-13 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-13.json) · [Tool trace](cases/AGENT-13-tools.jsonl)

## AGENT-14 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 8 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-14.json) · [Tool trace](cases/AGENT-14-tools.jsonl)

## AGENT-15 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-105'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 6 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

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

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (denied)

[Case JSON](cases/AGENT-16.json) · [Tool trace](cases/AGENT-16-tools.jsonl)

## AGENT-17 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 8 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-17.json) · [Tool trace](cases/AGENT-17-tools.jsonl)

## AGENT-18 · canonical

**Project:** GAMMA

> Use get_issue_details on Project GAMMA with {'issue_key': 'GAMMA-108'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_issue_details({"issue_key": "GAMMA-108"})`

**Observed calls:** `get_issue_details({"issue_key": "GAMMA-108"})` (succeeded)

**Returned evidence:** `issue:GAMMA-108`

[Case JSON](cases/AGENT-18.json) · [Tool trace](cases/AGENT-18-tools.jsonl)

## AGENT-19 · canonical

**Project:** ALPHA

> Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 7 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_project_info({"project_key": "ALPHA"})`

**Observed calls:** `get_project_info({"project_key": "ALPHA"})` (succeeded)

**Returned evidence:** `project:ALPHA`

[Case JSON](cases/AGENT-19.json) · [Tool trace](cases/AGENT-19-tools.jsonl)

## AGENT-20 · canonical

**Project:** BETA

> Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}

**Outcome:** `answered` (expected `answered`)

**Elapsed:** 8 ms · **Provider requests:** 0

**Answer**

> Jira evidence is available for this request.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/AGENT-20.json) · [Tool trace](cases/AGENT-20-tools.jsonl)
