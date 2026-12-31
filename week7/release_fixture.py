"""Synthetic release data and a deterministic model for the release project only."""

PROJECT = "RELEASECHECK"
REQUESTER = "release-check-requester"
REVIEWER = "release-check-reviewer"
SPRINT = 1
ISSUE = {
    "issue_key": PROJECT + "-1", "project_id": PROJECT, "sprint_id": SPRINT,
    "status": "In Progress", "summary": "Check the release review handoff", "blocker": None,
    "assignee": None, "due_date": None, "priority": "P2", "issue_type": "Task",
}
DOCUMENT = {
    "doc_id": "RELEASECHECK-NOTES", "project_id": PROJECT,
    "title": "Synthetic review handoff",
    "source": "week7/release_fixture.py", "approved": True, "effective": "1970-01-01",
    "body": "# Review handoff\nThe reviewer checks release readiness and records approval before delivery.\n"
            "# Release checks\nReview the evidence links before marking a report ready for delivery.",
}


def vector():
    return [1.0, *([0.0] * 1535)]


def seed_release_project(db):
    from week7.documents.ingest import ingest

    db.execute("INSERT INTO projects VALUES(%s) ON CONFLICT DO NOTHING", (PROJECT,))
    ingest(db, [DOCUMENT])
    db.execute("UPDATE chunks SET embedding=%s::vector WHERE doc_id=%s AND embedding IS NULL", (str(vector()), DOCUMENT["doc_id"]))


def release_provider(_cfg, _deadline):
    from week7.reporting.demo import DemoProvider

    class ReleaseProvider(DemoProvider):
        def embed(self, queries, **_options):
            return [vector() for _ in queries]

    return ReleaseProvider(batches=1)
