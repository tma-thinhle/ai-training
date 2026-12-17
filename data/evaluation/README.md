# Training-only evaluation fixtures

These are **illustrative public fixtures** so members can reproduce local checks. An AI Lead should independently maintain 20–30% **hidden** scenarios OUTSIDE this shared starter kit for final assessments.

- `issue_classification_gold.json`: 20 labeled issues
- `retrieval_gold.json`: 20 queries with relevant document IDs; for strict Recall@5 use a mentor-reviewed relevance set because more than one source may support a repeated fact
- `rag_gold.json`: 30 questions including unknown and unauthorized cases
- `agent_cases.json`: 20 scenarios (includes unauthorized requests)
- `my_agent_cases.json`: 19 Jira workflow scenarios for `data/jira/workflow_issues.json`, frozen at December 15, 2026. Includes expected tool paths, cited evidence, and answer criteria. Run `python -m week5.evaluation.run --suite workflow --mock` for the fixed-routing baseline.
- `security_cases.json`: 10 adversarial and safety scenarios
- `retrieval_abstention.json`: questions, expected actions/answers and evidence quotes together; 60 closed-book cases (30 answer, 24 abstain, 6 clarify), split into calibration/held-out. Corpus: `data/retrieval-abstention/`. Run: `python -m week3.run test --dataset retrieval-abstention`.
- `long_challenge.json`: one file containing 40 harder answerable questions, reference answers and source quotes for the existing ten long documents; 10 cases require two documents. Run: `python -m week3.experiment --dataset long-documents --questions data/evaluation/long_challenge.json`.

No real customer/project confidential data is included.
