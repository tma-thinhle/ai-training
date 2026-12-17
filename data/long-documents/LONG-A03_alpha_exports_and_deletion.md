# Alpha export delivery and deletion evidence

Document ID: LONG-A03
Project ID: ALPHA
Revision: synthetic training edition 1

This fictional handbook follows an Alpha data export from request intake through delivery and eventual deletion. It separates the export job, the downloadable artifact, the delivery receipt, and the deletion instruction. All names and controls are invented for retrieval experiments. The aim is to preserve enough surrounding operational context that a search must identify the relevant passage. A paragraph about how a file is assembled should not be mistaken for a rule about how long a recipient can download it.

## Request scope and ownership

The requesting operator selects a project and a report purpose. The service checks the operator's current project membership before creating a job. A previously successful export does not authorize another export after a role change. The job record preserves the evaluated membership version and the selected filters. This lets a reviewer reconstruct the requested scope without treating the contents of a spreadsheet or an email attachment as authoritative evidence of what the service was asked to produce.

Each job has a single accountable request owner and a separate delivery contact. The owner approves the export scope; the contact receives availability notices. Changing the contact does not change the data selection or grant the contact project membership. This distinction prevents a bounced email from turning into an informal request for broader access. If ownership changes while work is queued, the service records a reassignment event rather than overwriting the original request attribution.

The export selection is resolved against a stable input revision. New project activity can continue while the export is assembled, but it belongs to a later revision. The resulting artifact therefore describes a defined point in the source history. Reviewers comparing an export with a live dashboard must account for that boundary. An apparent missing row may simply have been created after the selected revision and should not automatically trigger a repair of the export.

The intake screen includes a free-form business explanation, but that explanation is not executable filtering logic. The service preserves the actual structured filters alongside it. If the explanation and filters disagree, the owner resolves the discrepancy before processing begins. An operator cannot approve an overly broad structured request merely by writing a narrow-sounding description. The preserved filters remain the primary evidence of which records the export was intended to include.

## Artifact construction

The builder partitions source records into internal work units and tracks completion for each unit. A successfully uploaded work unit does not by itself establish that the complete export exists. The final assembly step verifies that every planned unit has an outcome and that the output manifest names the assembled files. Partial outputs remain in a staging area. They are not presented to a recipient as complete simply because one of the files can be opened.

The manifest records file names, record counts, source revision, and content digests. A digest comparison detects a changed file, while a count comparison can detect a missing or extra row group. Neither check establishes that the requested filters were appropriate. Scope correctness comes from the approved request and its selection logic. The review therefore examines both the request identity and artifact identity instead of treating a matching file checksum as complete approval of the export.

Failed work units retain their error classifications and remain part of the planned total. The builder does not remove a failed unit from the denominator to improve the displayed completion percentage. A retry keeps the original work-unit identity and records the new attempt separately. This arrangement makes interrupted exports diagnosable: a reviewer can see which inputs were planned, which attempts occurred, and which artifacts were actually incorporated into the final assembly.

The artifact format uses an explicit schema version. Optional columns can be absent by design, but required columns cannot silently disappear because they contained empty values in one run. Consumers use the manifest's schema version when interpreting column names and values. A later application release does not retroactively change the meaning of an older export. Corrections create a replacement artifact with a new identity and a link to the superseded result.

## Download access and delivery

An Alpha export download link expires 18 hours after artifact publication. The expiry begins when the completed artifact becomes available, not when the original request was submitted or when a notification email was opened. Publication is a recorded service event. Retrying a notification does not publish another artifact or restart the access window. This keeps the access decision connected to the artifact lifecycle rather than the behavior of an external messaging service.

The availability notice contains a job reference and a route to the authenticated download screen. It does not include the exported data itself. Access to that screen is checked using current membership and the artifact's approved project scope. A copied notice is therefore not sufficient to retrieve the file. The notice can help an authorized operator locate the job, but its text is not a transferable grant to anyone who receives the message.

A recipient acknowledgement creates a delivery receipt separate from transport logs. A mail provider's delivery confirmation only shows that a notice reached a messaging endpoint. It does not establish that the intended recipient obtained the artifact. The receipt links the authenticated recipient, artifact identity, and acknowledgement time. If a delivery dispute occurs, reviewers distinguish those events rather than inferring successful export delivery from a green email-status indicator.

Renewing access requires a new reviewed delivery decision. Staff do not edit the publication timestamp or reuse an obsolete link to make an expired artifact appear newly published. The replacement decision retains a reference to the earlier artifact and the reason for renewal. If the data selection itself needs to change, the owner creates a new export request. Delivery troubleshooting cannot quietly change which source records were approved for disclosure.

## Deletion planning and holds

Alpha's deletion grace period is seven days after a confirmed recipient receipt. The grace timer is attached to that receipt and the artifact identity. An export with no confirmed receipt remains in the undelivered workflow instead of acquiring an invented delivery time. Operators reviewing a deletion queue must check which lifecycle event began the timer. A request-submission date or a notice-delivery event does not satisfy this condition.

A deletion hold names a specific artifact and a reviewed investigation case. It prevents the scheduled removal from proceeding while the case remains active, but it does not extend download access. The service can retain an inaccessible artifact for an investigation without making it available to ordinary recipients. Treating retention and access as the same decision would allow an investigation hold to become an accidental extension of ordinary download privileges.

The deletion worker may remove an artifact only when its grace period has ended and no active investigation hold exists. It checks both conditions against current records immediately before removal. A planner's earlier eligibility calculation is useful for scheduling, but it is not final permission to delete. If a hold appears after planning, the worker preserves the artifact and records why the planned action was deferred rather than forcing the earlier plan through.

Removing the downloadable files leaves a minimal tombstone containing the artifact identity, removal outcome, and audit reference. The tombstone is not an alternate copy of the exported rows. Its purpose is to explain why a historical job no longer has a downloadable artifact. Reviewers should not infer that the absence of payload data means the job never ran. The tombstone and preserved manifest identity keep that history distinguishable from a failed build.

## Monitoring and recovery

The operator dashboard reports build failures, undelivered exports, blocked removals, and completed removals separately. A healthy build queue does not establish that the deletion queue is healthy. A blocked removal may be expected because of a reviewed hold, while an undelivered export may require contact correction rather than rebuilding data. Reviewers use the relevant state and owner before routing the case, instead of creating a generic incident for every non-completed row.

Deletion failures are retried through the original removal instruction, with a separate attempt record. The worker verifies artifact identity before each attempt so that an old instruction cannot remove a replacement artifact with a similar display name. Operators retain partial storage-provider responses for diagnosis in a restricted case record. The general dashboard shows only a classification and a correlation reference, avoiding an accidental second publication channel for export contents.

Recovery of a failed build starts from the approved source revision and filters. Recovery of a failed notification starts from the existing artifact publication. Recovery of a failed deletion starts from the reviewed removal instruction. These starting points are deliberately different. Repeating the entire lifecycle for every failure can create duplicate artifacts and confusing receipts. The accountable reviewer identifies the failed stage and preserves evidence that later stages were not incorrectly treated as complete.

Monitoring samples include jobs that failed or remain unfinished. A dashboard built only from completed exports would systematically miss the states that need attention. Reviewers compare both totals and identities, especially when work has been reassigned or replaced. The report retains a reason for every planned job that has not reached its expected terminal state. This gives a later investigator a reproducible account rather than a success percentage with an unexplained denominator.

## Review exercises and handover

In a synthetic exercise, an availability notice was delivered promptly but the recipient never acknowledged the artifact. A cleanup report initially treated the notice as proof of delivery. The reviewer separated messaging evidence from the recipient receipt and returned the artifact to the undelivered lane. The correction preserved the publication event and notification history. It did not invent a receipt or alter the export's approved selection to make the dashboard look consistent.

Another exercise involved a hold added after a batch planner had selected an artifact for removal. The worker's final condition check deferred the removal, and the case record explained the disagreement with the earlier plan. That difference was expected because the planner and worker observed different moments in the lifecycle. Reviewers evaluated whether each decision used the evidence available at its own checkpoint instead of requiring every intermediate plan to equal the final outcome.

Handover notes identify unfinished work by job and artifact identities, not by recipient nicknames or spreadsheet titles. The incoming operator can locate the same source revision, manifest, receipt, and hold records from those identifiers. Free-form conversation remains supplementary context. It must not become the only place where a critical lifecycle decision is recorded. A colleague should be able to continue the case even when an old chat room or browser session is unavailable.

Changes to this fictional policy create a new revision and a documented migration rule for existing jobs. Historical receipts, publication events, and removal attempts retain their original meanings. The handbook separates process evidence from the quality of the exported information: a technically complete export can still reflect an unsuitable request. Training exercises should inspect the relevant passage and its conditions before concluding that a successful status proves the underlying business decision was sound.
