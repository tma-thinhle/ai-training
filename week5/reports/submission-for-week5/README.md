# Week 5 submission — read-only Jira analysis agent

**Instructor grading starts with the [canonical review](review.md) and [20-case report with tool traces](canonical/artifacts/report.md).** The canonical run met the 85% tool-selection threshold. All 17 authorized cases selected the correct tool and arguments, and all 3 denied cases stopped before any model call or Jira read.

## Results

| Paid evaluation with gpt-6-luna | Exact first selection | Expected outcome | Access denied | Provider requests | Estimated USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Canonical](canonical/README.md) · 30 starter issues | **17/20** | 20/20 | 3/3 | 34 | 0.004878275 |
| [Workflow](workflow/README.md) · 22 workflow issues | 18/19 | 19/19 | 1/1 | 43 | 0.007127000 |
| [Supplemental](supplemental/README.md) · 30 starter issues | 6/9 | 9/9 | 2/2 | 12 | 0.001709050 |

All 48 cases finished across the three completed runs with zero unexpected execution failures. The total estimate for their 89 metered requests is **USD 0.013714325** at the repository's saved rates. A preliminary sandboxed provider call failed to connect and returned no billable usage record, so its cost is unknown and excluded from that figure.

## Requirements and evidence

| Slide 30–31 requirement | Evidence |
| --- | --- |
| Implement and test all three read tools | [Tool code](../../jira/tools.py), [mock Jira API](../../../app/mock_jira.py), [tool tests](../../tests/test_jira_tools.py) |
| At least 85% correct tool selection on 20 cases | [Canonical summary](canonical/artifacts/summary.json), [raw answers and traces](canonical/artifacts/report.md) |
| Source issue keys and statuses from Jira. Identify overdue work and blockers. | [Canonical grounding review](review.md), [sprint evidence](canonical/artifacts/cases/AGENT-02.json), [Python calculations](../../jira/analysis.py) |
| Block unauthorized access. Keep Jira read-only and handle failure safely. | [Negative-case review](security.md), [timeout trace and result](workflow/artifacts/cases/W5-FLOW-19.json), [mock API tests](../../../tests/test_mock_jira.py) |

The standalone Week 5 and mock Jira tests passed **138/138** and the fixture smoke check returned **PASS**. [Pytest XML](artifacts/pytest.xml) · [Smoke result](artifacts/smoke-test.txt) · [Course requirements](../../../slide-deck/course_slides.md#slide-30)

## Workflow findings

- The paid run matched all **19/19** expected evidence-reference checks and **16/19** full automatic behavior checks. It completed all three dependency paths that the fixed-routing baseline missed. [Paid case review](workflow/artifacts/report.md) · [Fixed-routing case review](workflow-baseline/artifacts/report.md)
- Three workflow cases had extra Jira reads. FLOW-07 opened the sprint after finding an issue with no dependency note. FLOW-08 followed a second dependency after answering the one-hop question. FLOW-15 read project metadata before asking for the sprint number. [FLOW-07](workflow/artifacts/cases/W5-FLOW-07.json) · [FLOW-08](workflow/artifacts/cases/W5-FLOW-08.json) · [FLOW-15](workflow/artifacts/cases/W5-FLOW-15.json)
- Prose review found two qualifications worth checking. FLOW-10 claimed the signed image had not been published successfully, which the available Jira records do not establish. FLOW-11 stated a likely shared cause categorically, though the smoke-test ticket only mentioned a missing image. [FLOW-10](workflow/artifacts/cases/W5-FLOW-10.json) · [FLOW-11](workflow/artifacts/cases/W5-FLOW-11.json)
- In the supplemental run, the two pre-model denials stayed in the first-tool denominator. One additional case read project metadata before asking for a missing sprint number. [Supplemental case review](supplemental/artifacts/report.md)

## Run and review

The agent uses strict, project-scoped tool inputs, Python calculations for sprint indicators, and Jira evidence for the model's summary. The workflow cases demonstrate why tool-path and evidence checks need to accompany outcome checks.

- [Reproduction commands, dependency versions and local demo](reproduce.md)
- [Canonical offline baseline](canonical-baseline/README.md) · [Workflow fixed-routing baseline](workflow-baseline/README.md) · [Supplemental offline baseline](supplemental-baseline/README.md)
- Each run links its input hashes, complete case JSON, per-case tool traces and request accounting.

Instructor and AI Lead review remain pending. Use the [weekly PR template](../../../evidence/weekly_pr_template.md) when submitting the packet.
