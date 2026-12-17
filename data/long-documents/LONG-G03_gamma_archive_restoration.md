# Gamma research archive restoration and release

Document ID: LONG-G03
Project ID: GAMMA
Revision: synthetic training edition 1

Gamma maintains a fictional archive of software-experiment artifacts and synthetic research tables. This handbook follows restoration requests, source selection, staging, validation, and release to an approved workspace. It does not describe real confidential research data or a commercial storage product. The rules are invented for controlled retrieval tests. Similar words such as publication, receipt, and manifest occur in other project documents, but they refer here to archive and workspace objects with their own identities and conditions.

## Archive and request identities

An archive identity refers to a sealed source snapshot. Its manifest lists the artifact identities and the source revision from which they were collected. A restoration request identifies the archive, requesting project, selected subset, and intended workspace. A familiar archive name is not enough to select a snapshot because later seals may reuse the same display label. Reviewers compare stable identities before interpreting the contents of a restored folder or a historical validation report.

The server evaluates the requester's project scope before selecting archive entries. A project value supplied by an interactive client is a request rather than a permission grant. Shared storage infrastructure does not make every archive visible to every project. The entry-selection query applies the trusted scope before limiting results. This prevents unrelated archives from occupying candidate positions and makes an unexpected foreign-project row an explicit failure rather than an unreported display adjustment.

The selected subset is fixed in the request manifest before transfer begins. A user can request a new subset through another reviewed request, but the active job does not silently expand when an operator notices additional interesting artifacts. Stable selection boundaries allow progress and completeness to be measured. Without them, a report could appear incomplete because the target kept growing, or appear complete because missing artifacts were quietly removed from the intended set.

Historical archive metadata remains separate from current workspace state. A workspace may already contain a similarly named file from another exercise. The restoration process records target identities and planned handling for such conflicts. It does not assume that matching file names establish matching contents. A reviewer resolving a conflict should be able to determine which source snapshot and target decision produced the result without relying on the order in which folders were opened.

## Ticket lifecycle

A restoration ticket tracks eligibility, selected input, staging progress, validation, and release as distinct states. An accepted request can still be waiting on source availability. A completed transfer can still be waiting on validation. The operator view preserves these distinctions so that one successful stage does not stand in for evidence about all later stages. An accurate handover identifies both the last confirmed event and the work that remains unresolved.

A Gamma restoration ticket expires 96 hours after its creation event. The ticket's expiry controls the ordinary restoration workflow and is separate from retention of the sealed archive itself. A delayed availability notice does not restart the ticket window. Reviewers inspect the creation identity when interpreting expiry rather than substituting a recent message timestamp. Historical ticket records remain available to explain why a request can no longer proceed under its original authority.

An expired ticket can be referenced by a new reviewed request, but its creation timestamp is never edited to make it appear current. The new request states whether it selects the same archive subset or a changed one. This preserves the difference between resuming authorized work and approving a different restoration. A copied ticket identifier is useful context for review, but it does not automatically grant the new request the old request's selection or workspace permissions.

The owner can cancel a request that has not been released, with a recorded reason and target-state outcome. Cancellation stops future scheduling where possible; it does not claim that already transferred staging objects never existed. Cleanup progress remains visible until the staging area is confirmed handled. Reviewers therefore distinguish the cancellation decision from its execution, just as they distinguish request acceptance from actual transfer completion.

## Staging and transfer

The worker transfers selected artifacts into a request-specific staging area. Ordinary workspace readers cannot inspect that area through the published-artifact endpoint. This prevents partially transferred data from appearing as a complete restored snapshot. The staging manifest tracks every selected artifact and preserves pending or failed entries. A report based only on successfully copied files would hide the source entries that still prevent the request from reaching its intended state.

Transfer attempts retain the original source identity and planned target identity. A retry does not create another logical artifact merely because a transport connection changed. The worker compares available partial data with the source manifest before resuming. If identity cannot be established, the attempt is classified for review. Reusing partial bytes without their source reference could combine content from different seals while producing a folder that looks superficially complete.

The worker reports availability, transfer progress, and validation readiness separately. An archive service acknowledging a request does not establish that all selected objects are readable. Likewise, a progress indicator reaching its copied-byte target does not establish that the copied objects match the source manifest. Reviewers follow the state associated with the reported problem rather than using a single high percentage as evidence for the complete restoration lifecycle.

Target conflicts require an explicit handling decision recorded against the request. The worker can stage an artifact without overwriting an existing published workspace object. An approved replacement preserves a relation between the superseded and new identities. The report must make that decision visible so that a later reader can explain which revision was active for an experiment. A display name alone cannot carry that history reliably.

## Manifest and content validation

Gamma requires both a matching manifest digest and matching declared row counts before a staged restoration can be released. The digest checks artifact identity, while row counts check the expected table contents at a coarse structural level. A copied object can have the correct file name and still fail these checks. The validation report links the observations to the selected archive manifest so that the outcome can be reproduced independently of a transient staging screen.

The validator distinguishes artifact identity from semantic suitability for a later experiment. A table can match its sealed source perfectly while being unsuitable for a new research question. Restoration validation establishes that the intended snapshot was recovered. It does not establish that a downstream analysis will be valid. The report states that boundary explicitly so that a technically successful transfer is not mistaken for approval of every later use of the restored contents.

Validation preserves missing, mismatched, and unexpected artifact identities as separate diagnostic lists. A matching total count cannot hide one missing source artifact replaced by an unrelated object. The validator compares identities and required attributes, not just an aggregate size. This makes the failure actionable: an operator can inspect a concrete source or target discrepancy rather than infer correctness from a reassuring number of files in a directory.

Gamma also requires a second reviewer to approve the restored workspace's project scope before release. This review concerns where the restored data becomes visible and is distinct from the transfer worker's content checks. A valid source snapshot does not authorize publication into an arbitrary workspace. The approval references the actual target workspace identity, so a later target change cannot silently inherit a review performed for a different destination.

## Release and post-release evidence

Release switches an approved staged result into the workspace's visible artifact set. The release record names the source archive, restoration request, validation report, target workspace, and scope approval. It remains distinct from the worker's transfer completion event. Reviewers can therefore tell whether a validated restoration was actually made available or remained staged. A successful validator status alone does not establish the visibility that an ordinary workspace user experienced.

The workspace retains the source seal identity with released artifacts. Later readers can identify which snapshot an experiment used even after a newer archive becomes available. A new restoration does not rewrite that historical association. Reports comparing experiments should name their source seals and settings explicitly. Otherwise, a change in result might be attributed to a processing method when it actually came from a different restored source revision.

Post-release monitoring checks that the intended workspace can resolve the released artifact identities. It also includes a denied lookup from another project. A missing response caused by an unavailable service is recorded as an operational error rather than a successful access denial. This prevents a broken read path from appearing to satisfy the scope boundary. Reviewers need explicit evidence of both allowed visibility and expected rejection under the exercise's trusted project assignments.

Failures discovered after release create a review case linked to the original restoration and visible workspace revision. The case records the affected identities and the action taken to restrict or replace them. Historical validation results are preserved under their original inputs. A later failure can qualify the interpretation of an earlier result without requiring the system to rewrite the earlier observations as if they had already contained information discovered afterward.

## Exercises and operator handover

In one synthetic exercise, a staging folder contained the expected number of files but one identity belonged to another restoration. The count-only check looked healthy. Identity comparison exposed the missing expected object and the unexpected replacement. Reviewers used the retained source manifest to resolve the discrepancy. The case illustrates why apparent completeness and actual correspondence are different questions, especially when a workspace already contains similarly named artifacts from previous exercises.

Another exercise recovered a sealed table correctly but attempted release into a workspace whose project assignment had changed. The content checks remained valid for the source snapshot, while the target review no longer supported publication. The operator preserved both outcomes and returned the request to scope review. This avoided treating a correct digest as a universal permission grant or inventing a content defect to explain an access decision.

Handover notes identify unfinished tickets, selected source seals, staged target identities, validation reports, and outstanding scope approvals. A colleague can inspect the same evidence without reopening the previous operator's complete browser history. A note that restoration is almost done is insufficient because it does not identify which stage is complete. Stable references and explicit unresolved conditions make the next action accountable and reduce repeated investigation of already established facts.

This fictional handbook is versioned for retrieval comparisons. Source text and question labels should be frozen before testing a chunking method. Questions about ticket expiry, content validation, and workspace release refer to different passages even though they share one document. A retrieved chunk containing only the archive introduction would identify the correct handbook while omitting the answer conditions. That distinction is the reason to retain precise supporting passages in the experimental reference fixture.
