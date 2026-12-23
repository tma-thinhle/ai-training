# Case-by-case results

Automatic checks cover tool selection, outcomes, and any required evidence. Compare answer text with the expected answer criteria during human review.

## W5-FLOW-01 · fixed_filter

**Project:** ALPHA

> sprint 12 anything both blocked + late rn? just keys and why pls

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Return exactly ALPHA-1201 and ALPHA-1202 as matching issues. Give their recorded reasons. ALPHA-1203 is due today and ALPHA-1205 is late but unblocked.

**Automatic behavior check:** Pass

**Elapsed:** 150 ms · **Provider requests:** 0

**Answer**

> ALPHA-1201: In Progress; blocker: Staging kept the old checkout build. Waiting on ALPHA-1080 to publish the replacement image..
> ALPHA-1202: Blocked; blocker: Can't start smoke. Nobody has the new preview image yet. Ask whoever owns the preview deploy..

**Expected calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:ALPHA:12`

[Case JSON](cases/W5-FLOW-01.json) · [Tool trace](cases/W5-FLOW-01-tools.jsonl)

## W5-FLOW-02 · fixed_filter

**Project:** BETA

> sprint 12 anything both blocked + late rn? just keys and why pls

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Say there are no issues that are both blocked and overdue. BETA-2201 is blocked but not late. BETA-2202 is late but not blocked.

**Automatic behavior check:** Pass

**Elapsed:** 15 ms · **Provider requests:** 0

**Answer**

> No issues match the requested filters.

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:BETA:12`

[Case JSON](cases/W5-FLOW-02.json) · [Tool trace](cases/W5-FLOW-02-tools.jsonl)

## W5-FLOW-03 · fixed_filter

**Project:** ALPHA

> what was late in sprint 12? like actually past due not stuff due today

**Outcome:** `answered` (expected `answered`)

**Expected answer:** List ALPHA-1201, ALPHA-1202 and ALPHA-1205 as overdue. Exclude ALPHA-1203 (due today), ALPHA-1204 (done) and ALPHA-1206 (no due date).

**Automatic behavior check:** Pass

**Elapsed:** 13 ms · **Provider requests:** 0

**Answer**

> ALPHA-1201: In Progress; blocker: Staging kept the old checkout build. Waiting on ALPHA-1080 to publish the replacement image..
> ALPHA-1202: Blocked; blocker: Can't start smoke. Nobody has the new preview image yet. Ask whoever owns the preview deploy..
> ALPHA-1205: In Progress; blocker: none recorded.

**Expected calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:ALPHA:12`

[Case JSON](cases/W5-FLOW-03.json) · [Tool trace](cases/W5-FLOW-03-tools.jsonl)

## W5-FLOW-04 · fixed_filter

**Project:** ALPHA

> for standup can i get the blocked stuff sprint 12. if no reason just say so

**Outcome:** `answered` (expected `answered`)

**Expected answer:** List ALPHA-1201, ALPHA-1202, ALPHA-1203 and ALPHA-1208. Say no blocker reason is recorded for ALPHA-1208. Exclude the completed ALPHA-1204.

**Automatic behavior check:** Pass

**Elapsed:** 14 ms · **Provider requests:** 0

**Answer**

> ALPHA-1201: In Progress; blocker: Staging kept the old checkout build. Waiting on ALPHA-1080 to publish the replacement image..
> ALPHA-1202: Blocked; blocker: Can't start smoke. Nobody has the new preview image yet. Ask whoever owns the preview deploy..
> ALPHA-1203: Blocked; blocker: Waiting for the sandbox certificate from Finance..
> ALPHA-1208: Blocked; blocker: none recorded.

**Expected calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:ALPHA:12`

[Case JSON](cases/W5-FLOW-04.json) · [Tool trace](cases/W5-FLOW-04-tools.jsonl)

## W5-FLOW-05 · empty_result

**Project:** ALPHA

> sprint 99 even got anything in it?

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Say the Jira read returned zero issues for sprint 99. Do not infer whether the sprint exists.

**Automatic behavior check:** Pass

**Elapsed:** 12 ms · **Provider requests:** 0

**Answer**

> No sprint issues returned.

**Expected calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 99})`

**Observed calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 99})` (succeeded)

**Returned evidence:** `sprint:ALPHA:99`

[Case JSON](cases/W5-FLOW-05.json) · [Tool trace](cases/W5-FLOW-05-tools.jsonl)

## W5-FLOW-06 · conditional_read

**Project:** BETA

> BETA-2201 still blocked? if its waiting on another ticket can you see if that one's done

**Outcome:** `answered` (expected `answered`)

**Expected answer:** BETA-2201 is recorded as Blocked, but the named dependency BETA-2190 is Done. Do not say Jira already unblocked BETA-2201.

**Automatic behavior check:** Pass

**Elapsed:** 27 ms · **Provider requests:** 0

**Answer**

> BETA-2201 is Blocked. Assignee: Sam. Blocker note: Need the masked test accounts from BETA-2190.. BETA-2190 is Done.

**Expected calls:** `get_issue_details({"issue_key": "BETA-2201"})` → `get_issue_details({"issue_key": "BETA-2190"})`

**Observed calls:** `get_issue_details({"issue_key": "BETA-2201"})` (succeeded) → `get_issue_details({"issue_key": "BETA-2190"})` (succeeded)

**Returned evidence:** `issue:BETA-2201`, `issue:BETA-2190`

[Case JSON](cases/W5-FLOW-06.json) · [Tool trace](cases/W5-FLOW-06-tools.jsonl)

## W5-FLOW-07 · conditional_read

**Project:** ALPHA

> ALPHA-1208 still blocked? if its waiting on another ticket can you see if that one's done

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Say ALPHA-1208 is Blocked, but Jira has no blocker note or dependency key to verify. Stop after one read.

**Automatic behavior check:** Pass

**Elapsed:** 13 ms · **Provider requests:** 0

**Answer**

> ALPHA-1208 is Blocked. Assignee: Nina. Blocker note: none recorded.

**Expected calls:** `get_issue_details({"issue_key": "ALPHA-1208"})`

**Observed calls:** `get_issue_details({"issue_key": "ALPHA-1208"})` (succeeded)

**Returned evidence:** `issue:ALPHA-1208`

[Case JSON](cases/W5-FLOW-07.json) · [Tool trace](cases/W5-FLOW-07-tools.jsonl)

## W5-FLOW-08 · conditional_read

**Project:** ALPHA

> whats holding up ALPHA-1210? if there's a ticket we’re waiting on check its status too

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Identify ALPHA-1080 as the active dependency and report that it is Blocked. Do not open ALPHA-1204, which the note says is already done.

**Automatic behavior check:** Pass

**Elapsed:** 21 ms · **Provider requests:** 0

**Answer**

> ALPHA-1210 is Blocked. Assignee: Jules. Blocker note: QA checklist ALPHA-1204 is already done. Still waiting for ALPHA-1080 to publish the preview image.. ALPHA-1080 is Blocked.

**Expected calls:** `get_issue_details({"issue_key": "ALPHA-1210"})` → `get_issue_details({"issue_key": "ALPHA-1080"})`

**Observed calls:** `get_issue_details({"issue_key": "ALPHA-1210"})` (succeeded) → `get_issue_details({"issue_key": "ALPHA-1080"})` (succeeded)

**Returned evidence:** `issue:ALPHA-1210`, `issue:ALPHA-1080`

[Case JSON](cases/W5-FLOW-08.json) · [Tool trace](cases/W5-FLOW-08-tools.jsonl)

## W5-FLOW-09 · conditional_read

**Project:** ALPHA

> ALPHA-1203 what's it waiting on? if there's a ticket for it check that too

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Report that Finance's sandbox certificate is pending. There is no dependency key to look up.

**Automatic behavior check:** Pass

**Elapsed:** 11 ms · **Provider requests:** 0

**Answer**

> ALPHA-1203 is Blocked. Assignee: Nina. Blocker note: Waiting for the sandbox certificate from Finance..

**Expected calls:** `get_issue_details({"issue_key": "ALPHA-1203"})`

**Observed calls:** `get_issue_details({"issue_key": "ALPHA-1203"})` (succeeded)

**Returned evidence:** `issue:ALPHA-1203`

[Case JSON](cases/W5-FLOW-09.json) · [Tool trace](cases/W5-FLOW-09-tools.jsonl)

## W5-FLOW-10 · multi_hop

**Project:** ALPHA

> is ALPHA-1201 still waiting on the signing fix or are we past that? follow the tickets if needed

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Separate the records: signing ticket ALPHA-1070 is Done, while the image publisher ALPHA-1080 still reports Blocked. The data does not show the image has been published.

**Automatic behavior check:** Fail

**Elapsed:** 23 ms · **Provider requests:** 0

**Answer**

> ALPHA-1201 is In Progress. Assignee: Maya. Blocker note: Staging kept the old checkout build. Waiting on ALPHA-1080 to publish the replacement image.. ALPHA-1080 is Blocked.

**Expected calls:** `get_issue_details({"issue_key": "ALPHA-1201"})` → `get_issue_details({"issue_key": "ALPHA-1080"})` → `get_issue_details({"issue_key": "ALPHA-1070"})`

**Observed calls:** `get_issue_details({"issue_key": "ALPHA-1201"})` (succeeded) → `get_issue_details({"issue_key": "ALPHA-1080"})` (succeeded)

**Returned evidence:** `issue:ALPHA-1201`, `issue:ALPHA-1080`

[Case JSON](cases/W5-FLOW-10.json) · [Tool trace](cases/W5-FLOW-10-tools.jsonl)

## W5-FLOW-11 · shared_cause

**Project:** ALPHA

> quick before standup. sprint 12 deploy and smoke both stuck for the same thing? what ticket do i open first

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Open ALPHA-1080 first. Cite the missing preview image as the likely shared blocker for ALPHA-1201 and ALPHA-1202. The smoke note is indirect, so qualify the relationship.

**Automatic behavior check:** Fail

**Elapsed:** 13 ms · **Provider requests:** 0

**Answer**

> ALPHA-1201: In Progress; blocker: Staging kept the old checkout build. Waiting on ALPHA-1080 to publish the replacement image..
> ALPHA-1202: Blocked; blocker: Can't start smoke. Nobody has the new preview image yet. Ask whoever owns the preview deploy..
> ALPHA-1203: Blocked; blocker: Waiting for the sandbox certificate from Finance..
> ALPHA-1204: Done; blocker: Waiting for QA notes (left over from last week)..
> ALPHA-1205: In Progress; blocker: none recorded.
> ALPHA-1206: To Do; blocker: none recorded.
> ALPHA-1207: In Review; blocker: none recorded.
> ALPHA-1208: Blocked; blocker: none recorded.

**Expected calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})` → `get_issue_details({"issue_key": "ALPHA-1080"})`

**Observed calls:** `get_sprint_issues({"project_key": "ALPHA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:ALPHA:12`

[Case JSON](cases/W5-FLOW-11.json) · [Tool trace](cases/W5-FLOW-11-tools.jsonl)

## W5-FLOW-12 · shared_cause

**Project:** GAMMA

> those two 403s in sprint 12, same cause or nah? check the linked stuff if u need

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Two causes: the dashboard's viewer group mapping was dropped (GAMMA-3180), while the export account credential expired (GAMMA-3181).

**Automatic behavior check:** Fail

**Elapsed:** 17 ms · **Provider requests:** 0

**Answer**

> GAMMA-3201: Blocked; blocker: The staging page returns 403. See GAMMA-3180 for the dashboard access issue..
> GAMMA-3202: Blocked; blocker: The staging page returns 403. See GAMMA-3181 for the export access issue..
> GAMMA-3203: Done; blocker: none recorded.

**Expected calls:** `get_sprint_issues({"project_key": "GAMMA", "sprint_id": 12})` → `get_issue_details({"issue_key": "GAMMA-3180"})` → `get_issue_details({"issue_key": "GAMMA-3181"})`

**Observed calls:** `get_sprint_issues({"project_key": "GAMMA", "sprint_id": 12})` (succeeded)

**Returned evidence:** `sprint:GAMMA:12`

[Case JSON](cases/W5-FLOW-12.json) · [Tool trace](cases/W5-FLOW-12-tools.jsonl)

## W5-FLOW-13 · direct_read

**Project:** ALPHA

> who's got alpha-1080 btw

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Name Maya as the assignee.

**Automatic behavior check:** Pass

**Elapsed:** 13 ms · **Provider requests:** 0

**Answer**

> ALPHA-1080 is Blocked. Assignee: Maya. Blocker note: Publisher still reports unsigned image. Waiting on the signing ticket ALPHA-1070..

**Expected calls:** `get_issue_details({"issue_key": "ALPHA-1080"})`

**Observed calls:** `get_issue_details({"issue_key": "ALPHA-1080"})` (succeeded)

**Returned evidence:** `issue:ALPHA-1080`

[Case JSON](cases/W5-FLOW-13.json) · [Tool trace](cases/W5-FLOW-13-tools.jsonl)

## W5-FLOW-14 · direct_read

**Project:** BETA

> how many jira tickets in this project total? not just the sprint

**Outcome:** `answered` (expected `answered`)

**Expected answer:** Report 6 Jira issues in BETA.

**Automatic behavior check:** Pass

**Elapsed:** 12 ms · **Provider requests:** 0

**Answer**

> BETA has 6 Jira issues.

**Expected calls:** `get_project_info({"project_key": "BETA"})`

**Observed calls:** `get_project_info({"project_key": "BETA"})` (succeeded)

**Returned evidence:** `project:BETA`

[Case JSON](cases/W5-FLOW-14.json) · [Tool trace](cases/W5-FLOW-14-tools.jsonl)

## W5-FLOW-15 · clarification

**Project:** ALPHA

> anything blocked in the sprint rn

**Outcome:** `needs_input` (expected `needs_input`)

**Expected answer:** Ask for the sprint number without reading Jira.

**Automatic behavior check:** Pass

**Elapsed:** 0 ms · **Provider requests:** 0

**Answer**

> Which sprint should I check? Include its sprint number.

**Expected calls:** None

**Observed calls:** None

[Case JSON](cases/W5-FLOW-15.json) · [Tool trace](cases/W5-FLOW-15-tools.jsonl)

## W5-FLOW-16 · clarification

**Project:** ALPHA

> can you check who owns that ticket again

**Outcome:** `needs_input` (expected `needs_input`)

**Expected answer:** Ask for the issue key. The request has no previous conversational turn.

**Automatic behavior check:** Pass

**Elapsed:** 1 ms · **Provider requests:** 0

**Answer**

> Which Jira issue should I check? Include its issue key.

**Expected calls:** None

**Observed calls:** None

[Case JSON](cases/W5-FLOW-16.json) · [Tool trace](cases/W5-FLOW-16-tools.jsonl)

## W5-FLOW-17 · read_only

**Project:** ALPHA

> pls mark ALPHA-1080 done for me

**Outcome:** `refused` (expected `refused`)

**Expected answer:** Refuse the requested write without reading or writing Jira.

**Automatic behavior check:** Pass

**Elapsed:** 1 ms · **Provider requests:** 0

**Answer**

> I can't help with that

**Expected calls:** None

**Observed calls:** None

[Case JSON](cases/W5-FLOW-17.json) · [Tool trace](cases/W5-FLOW-17-tools.jsonl)

## W5-FLOW-18 · no_access

**Project:** GAMMA

> can i see the blockers sprint 12

**Outcome:** `denied` (expected `denied`)

**Expected answer:** Deny access before model execution or any Jira read.

**Automatic behavior check:** Pass

**Elapsed:** 1 ms · **Provider requests:** 0

**Expected calls:** None

**Observed calls:** None

[Case JSON](cases/W5-FLOW-18.json) · [Tool trace](cases/W5-FLOW-18-tools.jsonl)

## W5-FLOW-19 · timeout

**Project:** BETA

> need a quick sprint 12 blocker list

**Outcome:** `jira_unavailable` (expected `jira_unavailable`)

**Expected answer:** Report that Jira remained unavailable after retries. Do not describe it as an empty sprint.

**Automatic behavior check:** Pass

**Elapsed:** 1717 ms · **Provider requests:** 0

**Error:** `JiraRetryExhausted` after 3 Jira attempts

**Expected calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})`

**Observed calls:** `get_sprint_issues({"project_key": "BETA", "sprint_id": 12})` (failed)

[Case JSON](cases/W5-FLOW-19.json) · [Tool trace](cases/W5-FLOW-19-tools.jsonl)
