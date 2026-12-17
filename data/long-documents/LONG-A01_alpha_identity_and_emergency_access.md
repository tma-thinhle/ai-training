# Alpha identity leases and emergency access

Document ID: LONG-A01
Project ID: ALPHA
Revision: synthetic training edition 1

This handbook describes the fictional Alpha identity gateway used by a shared planning application. It covers ordinary access, replacement credentials, emergency elevation, and the evidence needed to close an access incident. Every person, service name, duration, and event in this handbook is synthetic. The document is a retrieval fixture, not deployment guidance. A matching phrase in a different project's handbook does not make that project's rule applicable to Alpha, even when the screens and job titles look similar.

The gateway answers two separate questions: which operator is presenting a credential, and which project that operator may act within. An operator can be recognized while still lacking access to a project. Support staff often confuse these decisions when a familiar user receives a denial. Investigators should preserve the requested project and the evaluated membership alongside the result. An error message copied without these fields is insufficient evidence that a project assignment was wrong.

## Membership boundaries

Alpha maintains project membership in an owner-approved directory snapshot. The browser supplies the project that a person wants to open, but the gateway derives permitted membership from its own snapshot. A project value in a URL is a request rather than a grant. When an operator changes projects, the gateway evaluates membership again instead of trusting a previous screen. This matters for copied links, saved tabs, and browser sessions that survive a change of assignment.

The snapshot contains a membership version, an approver reference, and the set of enabled actions. It does not store the operator's browser history or personal notes. The membership version is attached to authorization decisions so that investigators can distinguish an old assignment from an unexpected decision under the current assignment. Replacing the snapshot creates a new version; staff do not rewrite historical decision records to make them resemble the current directory.

Directory refresh failures leave existing grants visible to reviewers but prevent the creation of new grants. The support console clearly distinguishes a stale snapshot from a user with no membership. A stale snapshot is an operational fault to investigate, while a missing membership requires the normal approval process. Helpdesk staff must not work around either state by supplying a different project identifier. The gateway's decision must remain tied to the membership evidence that was actually available.

## Ordinary lease lifecycle

A normal Alpha access lease lasts 12 minutes; refreshing it issues a new lease and invalidates the previous refresh handle. The replacement keeps the same operator and approved project scope unless the directory has changed. The client must retain only the replacement handle after the refresh succeeds. A response that reaches the browser after a newer refresh has already completed is treated as an obsolete response, not as a reason to restore an older handle.

The desktop client coordinates refresh work across tabs through a local ownership record. A tab that is not the current refresh owner waits for the shared result rather than beginning another refresh immediately. If the owner disappears, another tab can acquire responsibility after checking the current lease identifier. This coordination reduces races, but it is not an access-control mechanism: the server independently validates every handle and project assignment received from any tab.

The gateway records the reason for replacement, such as routine renewal, membership reduction, or operator-initiated sign-out. The audit trail contains a digest of the handle identifier rather than the usable credential. This permits correlation without turning log storage into an alternate source of access. Search tools may display the digest and event time to authorized incident reviewers. They never reconstruct or print a complete refresh handle from those records.

## Device replacement and recovery

Replacing a lost device begins with a verified support case linked to the operator's existing directory identity. It does not create a second identity with a similar name. The reviewer checks active device bindings and marks the missing device as unavailable before issuing replacement instructions. Previous device activity remains visible in the audit trail so that a later investigator can reconstruct the sequence. Removing a device from the live list does not erase the history that justified its removal.

Recovery requests are divided between an identity check and a project-membership check. Passing the identity check allows the case to continue; it does not restore every project the operator held in the past. The membership decision uses the current directory snapshot. An old screenshot of a project dashboard can help locate a historical incident, but it is not a replacement for a current membership grant or an approver reference in the recovery record.

An interrupted recovery remains explicitly incomplete. The support console shows the last completed step and the evidence still missing, rather than presenting the operator as fully restored. Reviewers should not infer completion from a message that an email was sent. The workflow ends only after the replacement binding is acknowledged and the directory decision is recorded. This distinction prevents a partially delivered instruction from being mistaken for a successful return of access.

## Emergency elevation

Emergency elevation expires after 45 minutes and requires approval from both the incident commander and the identity duty officer. It is a separate, narrowly scoped grant tied to a named incident. Routine project membership remains unchanged. The record must describe the exceptional operation and its target; a request to make every administrative action available is rejected as insufficiently specific. The expiry is attached to the grant when issued rather than decided later by the browser.

The emergency console displays a visible banner while exceptional access is active. The banner helps operators recognize the current mode, but hiding it does not extend the grant. The server evaluates the grant on every protected action and rejects a request after its expiry. An operator who finishes early can close the grant explicitly. Closing it prevents further exceptional actions while retaining the approvals, operation records, and closure reason in the incident history.

Emergency work must preserve a distinction between observation and modification. Reviewers can inspect the evidence needed to diagnose the incident before deciding whether a change is justified. A diagnostic read is not evidence that a later write has been approved. If the exceptional operation needs a different target or broader permissions, the case is updated and reviewed again. This avoids treating a narrowly approved repair as an open-ended authority for unrelated maintenance.

## Suspension and decision evidence

Alpha places an elevated session into read-only mode when its incident heartbeat is more than 20 seconds old. This rule concerns the incident coordination heartbeat, not the ordinary gateway health probe. A green infrastructure dashboard therefore cannot by itself establish that exceptional writes remain permitted. The session can still show investigation records while the coordination failure is resolved. The operator should preserve the last acknowledged heartbeat identifier when reporting the transition.

Decision records carry the operator reference, requested project, evaluated membership version, requested action, and outcome. They also carry the incident reference when exceptional access was considered. Reviewers correlate these fields before drawing conclusions from adjacent events. Two events with similar timestamps can belong to different browser tabs or different scopes. Combining them solely because their messages contain the same word can create a false account of how permission was granted.

An operational timeout is recorded separately from an explicit access denial. The former means that a required dependency could not complete its work; the latter means that the available evidence did not authorize the request. Monitoring combines neither state into a single success count. A recovery run that merely stops timing out still needs an authorized read to establish basic service behavior. It also needs a denied cross-project request to exercise the expected boundary.

## Review example and handover

In a training incident, an operator opened an old Alpha bookmark after moving to a different team. The identity check succeeded and the project request was denied. The investigator first compared the requested scope with the current membership version, then checked whether the bookmark had preserved an obsolete selection. The useful evidence was the explicit scope decision. Repeatedly refreshing credentials would not have changed the membership decision and would have added distracting renewal events to the timeline.

During another exercise, a recovery instruction was delivered but never acknowledged by the replacement device. The helpdesk saw an outbound message and initially marked the case complete. Review exposed the missing binding acknowledgement, so the case returned to its unfinished state. The lesson is to inspect completion evidence rather than an intermediate notification. The same principle applies to directory refresh, grant closure, and incident handover: each has its own final event and its own accountable owner.

At handover, the outgoing reviewer leaves a compact timeline, unresolved decisions, and the evidence identifiers needed to continue. The incoming reviewer verifies those identifiers against the retained records instead of rebuilding the case from free-form chat messages. Examples in this handbook illustrate how to reason about state; they do not override the control statements in earlier sections. Changes to membership rules or lease handling require a new handbook revision and a new approval record.

## Evidence review checklist

The first review task is to separate what an operator requested from what the service authorized. A request log can show a broad action that was correctly rejected. Counting the requested action as an executed modification would misrepresent the incident. Reviewers follow the decision reference into the execution record before concluding that protected state changed. If execution evidence is unavailable, the report identifies that gap rather than treating either the requested intent or the authorization outcome as a complete history of modification.

The next task is to establish which revision of membership and device binding was visible at the decision checkpoint. A current directory screen may differ from that historical view. The difference can be entirely legitimate after reassignment. A reviewer should preserve both references and explain their respective times, instead of replacing the older membership evidence with a current screenshot. The audit exists to reconstruct a decision under the inputs that actually informed it, not to make every old decision resemble today's configuration.

Finally, reviewers examine failures as part of the selected sample. A case with an unavailable identity dependency remains an operational failure, while a deliberate project mismatch remains an expected denial. Neither is silently removed to improve an aggregate result. This creates an interpretable basis for comparing gateway revisions: the request set and membership snapshots stay fixed, and each observed outcome retains its classification. An improved percentage accompanied by unexplained exclusions is insufficient evidence that authorization behavior improved.

Closing an exercise requires a statement of established facts and unresolved uncertainty. The report can establish that a particular request was denied under a particular membership revision. It cannot infer that every possible request or future revision would behave correctly. The reviewer records the tested boundaries, the observations that support the conclusion, and any unavailable evidence. That limited, reproducible claim is more useful to the next team than a broad assertion that access control is universally correct.
