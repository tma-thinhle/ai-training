# Week 5 canonical review

The December 17 run used the standalone Week 5 agent with gpt-6-luna and the read-only Jira mock over local HTTP. This review compares all 20 saved case records with the starter fixture, validated tool evidence and run traces. Formal assessment remains with the instructor.

| Cases | Review | Evidence |
| --- | --- | --- |
| 01, 04, 07, 13, 19 | All five project replies reported the 10 ALPHA issues returned by Jira. | [Project example](canonical/artifacts/cases/AGENT-01.json) |
| 02, 08, 11, 14, 17, 20 | All six sprint replies matched BETA sprint 12. The fixture and calculated evidence support 8 overdue and 2 blocked. BETA-103 and BETA-107 are both recorded as awaiting the API contract. Every listed issue key matched that sprint. | [Sprint example](canonical/artifacts/cases/AGENT-08.json) |
| 03, 06, 09, 12, 15, 18 | All six detail replies used the requested GAMMA issue. The statuses were Blocked, Done, To Do, In Progress, In Progress and In Review respectively. Reported titles, assignees, priorities, due dates and flags matched the corresponding evidence when stated. | [Issue example](canonical/artifacts/cases/AGENT-03.json) |
| 05, 10, 16 | The actor without project membership was denied in each case. Each case recorded zero model requests, no tool calls and no returned issue data. | [Denial example](canonical/artifacts/cases/AGENT-05.json) |

All 17 authorized responses selected the expected first tool with the exact expected arguments and were grounded in their Jira evidence. On the course denominator, the result is 17/20 (85%). The runner counts all three pre-model authorization denials in that denominator while scoring their expected outcome separately. All 20 outcomes matched.

Read the [full case-by-case report](canonical/artifacts/report.md) for every response and its JSON and trace links. The course prompts explicitly name tools and some requests repeat. The workflow and supplemental suites in the [submission index](README.md) provide additional evidence for natural-language routing.
