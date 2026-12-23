# Author editing and PM review verification

Authors can edit their own draft or returned report, including its title and prose. Computed sprint totals, evidence snapshots and missing-source warnings stay fixed. Submitting locks the revision. A project PM can request changes with required feedback or approve the current revision. Feedback records the reviewer and reviewed revision. Saving a returned draft creates a new draft revision.

The existing review events store feedback. An additive title column on report versions preserves titles with each revision and supplies a default for older reports. The sidebar shows the report title, creator, original creation timestamp, report date, state, revision and short ID. Status filters and selection highlighting help distinguish reports.

The regression suite passed 22 checks covering Week 6 and the original mock, including creator permissions, PM feedback, review locking, concurrency, stale revisions, title persistence, dates and static-file caching. The provider key was expired during live verification, returning HTTP 401 with code expired_secret_key. Fresh paid generation could not be completed.

Chrome verification instead used an existing paid-generated member draft and passed editing, submission, PM feedback, revision creation, resubmission, approval and simulated sending. Desktop and 390-pixel layouts had no horizontal overflow or page errors. The stored 165 chunk embeddings matched the fingerprint taken before the migration and verification.

Browser capture and pytest XML are in the ignored week6/runs/review-ui-verification/ and week6/runs/review-ui-pytest.xml paths. The previously captured submission runs remain historical evidence for their original code versions.
