# Week 5 reports

**Instructor grading starts with the [Week 5 submission](submission-for-week5/README.md).**

Each run has a short fixed README; raw evidence stays in artifacts/.
`python -m week5.evaluation.run --suite workflow --mock` generates a fresh folder
under `week5/runs/` with a scorecard and `artifacts/report.md` for case review.

Week 5 now runs as a standalone app. Never connect it to Week 4; refer to Week 4's
logic only when the user explicitly asks. December 8/11 results below are historical
snapshots, not verification of today's separate application. Raw artifacts retain
their original provenance.

| Data / purpose | Report |
| --- | --- |
| Current standalone app; full offline suite and isolation checks | [2026-12-13 standalone](verification/2026-12-13-standalone/README.md) |
| Historical retired integration; offline combined checks | [2026-12-11 integration](verification/2026-12-11-week4-integration/README.md) |
| Starter kit: 20 canonical cases, scripted selection | [2026-12-11 canonical](starter-jira/2026-12-11-integrated-canonical/README.md) |
| Nine generated natural-language cases, scripted selection | [2026-12-11 supplemental](supplemental/2026-12-11-integrated-natural-language/README.md) |
| Original prepared implementation on the older foundation | [2026-12-08 checks](verification/2026-12-08-local-checks/README.md), [canonical](starter-jira/2026-12-08-offline-canonical/README.md), [supplemental](supplemental/2026-12-08-offline-natural-language/README.md) |

[Implementation and commands](../README.md).
