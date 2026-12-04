# Gamma rig reservations and readiness evidence

Document ID: LONG-G01
Project ID: GAMMA
Revision: synthetic training edition 1

Gamma operates a fictional pool of desktop test rigs used to replay software-integration workloads. This handbook concerns reservation ownership, readiness records, interrupted sessions, and release back to the pool. It is not a safety or calibration manual for physical laboratory equipment. Every rig, operator, duration, and control is invented for a software retrieval fixture. Terms such as lease and heartbeat resemble other project manuals but refer here to reservation state and simulated fixture readiness.

## Reservation identity

A reservation identifies a project, a requested workload, an owner, and a selected rig class. The scheduler can recognize an owner while still rejecting the requested project scope. A project field supplied by a browser is evaluated against server-managed membership. Reviewers preserve the selected workload and evaluated scope in the reservation record. A successful sign-in or an old reservation screenshot does not establish authority to acquire another project's rig.

The reservation identifier remains stable while the assigned rig is being prepared. A different rig assignment is recorded as another assignment event, not as a new reservation with a similar display name. This allows a reviewer to follow the same requested work through preparation failures. It also avoids counting an assignment retry as an additional demand for capacity. The scheduler retains the original request even when no assignment can satisfy it.

The inventory view distinguishes available, preparing, checked out, and quarantined rigs. An unavailable rig is not automatically broken; it may be legitimately reserved or waiting on readiness evidence. Reviewers should inspect the state classification and its supporting reference before creating a repair case. A single unavailable total is useful for capacity visibility, but it cannot explain whether the limiting factor is demand, preparation progress, or an unresolved verification result.

An assignment belongs to one project scope for its active reservation. Shared hardware does not imply shared access to workload artifacts. The worker selects reservation data within the approved project and does not rely on a later display filter to conceal other projects' records. The same boundary applies to readiness logs and release evidence. A technician's ability to inspect inventory health is distinct from permission to open every project's workload outputs.

## Readiness and fixture identity

The readiness record links the rig identity, installed workload image, simulated fixture identity, and verification revision. A green infrastructure probe does not establish that the intended fixture is loaded. It can show that the worker process responds while the wrong workload image is active. Reviewers compare the recorded identities with the reservation requirements before interpreting the success of any individual readiness check.

Gamma treats a readiness calibration as applicable only when both the fixture ID and workload-image revision match the reservation. A result for another fixture or image remains historical evidence rather than a current readiness grant. The scheduler preserves the exact verification record used for its decision. It does not silently substitute whichever successful check is easiest to find in the rig's history. This makes a later mismatch diagnosable from stable identifiers.

The calibration exercise records expected synthetic outputs and observed outputs separately. A check that completes but produces different values is a failed verification, not a successful execution. Missing observations are explicitly incomplete. The report retains every planned check, including failed and unavailable entries, so that an improving percentage cannot be manufactured by dropping inconvenient cases. Reviewers can then distinguish a blocked preparation from a workload that actually passed its expected behavior.

Readiness revisions are immutable once associated with a checked-out reservation. If the workload image changes, the service records another revision and evaluates readiness again. The old record remains available to explain the earlier assignment. This avoids treating a historical successful check as proof of a later environment. A result can be completely valid for its recorded inputs while being irrelevant to the reservation that is currently waiting for a rig.

## Checkout and owner activity

Checkout records that the reservation owner has acquired the prepared assignment. Merely showing an assigned rig in a dashboard does not establish that the owner has started using it. The worker retains the checkout acknowledgement separately from scheduling and preparation events. Reviewers use that boundary when investigating idle capacity. An assigned-but-unclaimed rig and a checked-out rig whose owner disconnected require different recovery decisions.

Owner activity is represented by a reservation heartbeat associated with the checkout identity. The rig's infrastructure health probe is tracked separately. A healthy worker can have a missing owner heartbeat, and an active owner can be connected to a worker that reports a readiness fault. Combining those signals into one status would hide the decision each is intended to support. The operator view therefore shows the last acknowledged reference for both signals.

The service evaluates ownership on every reservation-modification request. A saved browser tab cannot extend a reservation after it has been reassigned. The request includes the intended checkout identity, and the server compares it with the active assignment. A mismatch produces an explicit rejection. The history remains useful for investigation, but a historical owner relationship is not treated as a current grant to stop or modify the workload.

Operators can record an early release when work finishes before the planned reservation end. That action changes future scheduling eligibility only after the release checks complete. It does not erase the owner's workload history or the readiness record used at checkout. The scheduler distinguishes an owner declaration of completion from confirmed cleanup. This prevents a polite completion message from placing a still-dirty rig back into the available pool.

## Heartbeat loss and release

Gamma reserves a checked-out rig for 25 minutes after owner-heartbeat loss before making it eligible for release review. Eligibility for review does not itself return the rig to the pool. The scheduler records when it first observed the missing heartbeat and preserves any subsequent owner activity. A restarted monitoring process uses that state rather than inventing a later loss time. The decision can therefore be reviewed without depending on the current uptime of the monitoring service.

If the owner reconnects before release is confirmed, the service evaluates the current reservation state instead of assuming the old browser is still authoritative. The reconnect event identifies the previous checkout and the current owner identity. A rig already reassigned through a completed release cannot be reclaimed by an obsolete session. The interface explains that mismatch without changing the active assignment merely to satisfy the returning browser's expectations.

Gamma returns a rig to the available pool only after workload artifacts are sealed and the cleanup verification record passes. Those references are attached to the release event. A worker that has stopped responding is not described as cleaned simply because its process disappeared from the live list. Unavailable evidence leaves the rig in a classified review state until an accountable recovery process determines what can be established about its remaining artifacts and configuration.

Cleanup verification uses the reservation's selected fixture and image identities as context. A generic successful health check is insufficient to demonstrate that the reservation's outputs were handled correctly. Reviewers inspect the sealed-artifact manifest and the recorded cleanup result separately. This separation helps diagnose cases where the workload finished successfully but release failed, without rerunning the workload unnecessarily or silently discarding outputs that should have remained attributable to the completed reservation.

## Monitoring and recovery evidence

Capacity reports show counts and identities for unclaimed assignments, active checkouts, release reviews, and quarantined rigs. A stable total can hide a reservation that has been stuck while other work turns over. The report therefore identifies the oldest unresolved item and its last confirmed transition. Reviewers can inspect progress on that same identity rather than infer recovery from a changing aggregate count or a temporarily quiet worker queue.

Recovery actions name the affected reservation and rig. An operator repairing a preparation failure should not acquire authority over another project's checked-out assignment because the rigs share a class. The action-selection query includes project scope and the intended state. A broad global selection followed by an interface filter would make the recovery target set difficult to audit and could cause unrelated work to occupy limited candidate positions.

The review sample is established before outcomes are inspected. It includes reservations that failed preparation or remain incomplete, not just the reservations that produced outputs. This makes the denominator interpretable when comparing worker revisions. If part of the sample cannot be reconstructed, the report preserves that limitation. Replacing it silently with an easier reservation would make the measured success rate answer a different question from the original exercise.

An owner-support case can reference the reservation timeline without exposing another project's artifact contents. The case records which identities were inspected and which state was established. Screenshots and free-form notes can explain the operator's experience, but they do not replace missing checkout or release events. A later reviewer should be able to reproduce the stated conclusion from retained structured evidence even when the original support conversation is no longer open.

## Exercise scenarios and revision notes

One synthetic exercise kept a worker healthy while the owner session stopped reporting activity. The dashboard's infrastructure indicator remained green, but the reservation entered its missing-owner workflow. Reviewers inspected the relevant heartbeat identity rather than treating the health indicator as proof that the owner remained present. The resulting timeline preserved both facts: the worker was responsive, and the reservation no longer had current owner activity.

Another exercise reused a prior successful readiness record after selecting a different workload image. The old result was internally valid for its original inputs, but it did not establish the new assignment's readiness. The mismatch was visible because fixture and image identities were retained. Reviewers used this case to distinguish a technically successful check from a check that actually supports the current decision. A report that retained only a green status would have hidden the problem.

At shift handover, operators identify unresolved reservations, assigned rigs, last confirmed owner events, and missing release evidence. A concise note describes the next accountable action and links the required records. It does not summarize every unresponsive rig as simply free or broken. The incoming operator should know which state is supported and which decision remains open before attempting another assignment or recovery action.

This handbook is fictional and versioned for controlled retrieval experiments. Comparisons should preserve the question labels and source revision while varying a chunking method. A returned passage about ordinary identity leases from Alpha is ineligible for a Gamma reservation question, even if it shares the words lease and heartbeat. Within this document, the relevant rule can also be far from the general introduction. Evidence-aware scoring is needed to tell those results apart.
