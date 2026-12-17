# Beta warehouse scanner handover and reconciliation

Document ID: LONG-B01
Project ID: BETA
Revision: synthetic training edition 1

This handbook describes a fictional Beta warehouse application that records parcel scans and custody handovers. It covers offline devices, event identity, reconciliation, handover acceptance, and the evidence needed to resolve a disputed movement. The example parcels and workers are synthetic. The handbook is a retrieval fixture rather than an instruction for a real warehouse. Its use of words such as receipt, replay, and acknowledgement is specific to parcel movement and should not be confused with export receipts or event controls in other projects.

## Parcels, scans, and custody

A parcel identity names the tracked physical item in the exercise. A scan identity names one observation of that item at a device. A custody record names the responsibility accepted by a receiving operator. These identities are linked, but they are not interchangeable. Multiple scans can describe the same parcel without creating multiple parcels. Likewise, a successful scan does not automatically establish that another operator accepted custody of the item.

The scan payload records the project, station, device, device-local sequence, and observed parcel label. The application checks the station's configured project before accepting the event. A label containing a familiar project name does not override that configuration. This prevents a copied label or a stale device selection from being used as a membership grant. Reviewers retain the configured station scope with the accepted record so that the boundary can be examined later.

The user interface separates an observed location from confirmed custody. A parcel may have been observed at the receiving station while its handover remains unresolved. That distinction is visible in both the station view and audit view. Operators should not close a dispute simply because the parcel appears on the right screen. They must inspect the transition that the screen represents and identify the evidence that establishes responsibility for the next part of the movement.

Corrections create a linked replacement observation rather than changing the original device event in place. The record explains whether the label was unreadable, the station selection was wrong, or the event duplicated an earlier observation. The original remains available to authorized reviewers. This allows an investigator to explain why an apparent movement was later discounted without pretending that the initial device report never happened.

## Offline scanner behavior

Beta retains acknowledged offline scan envelopes for 21 days on the device. Retention concerns the envelope history needed for reconciliation; it is separate from the queue of scans still waiting to upload. The device displays those groups separately. An acknowledged envelope can remain present without implying a current delivery failure. Removing it from the pending queue therefore does not erase the retained evidence that the device once submitted the observation.

Each offline envelope contains a stable device identifier, a local sequence, and a payload digest. Reconnecting the device does not assign new identities to its pending scans. The receiving service can recognize a retransmission and link it to the original acceptance. A repeated sequence with different contents becomes a review conflict. The application does not silently choose whichever copy arrived last, because that would hide a disagreement about what the device actually observed.

The scanner's local clock is supplementary evidence rather than the sole ordering authority. A device can remain offline while its clock changes or its battery is replaced. The service records the arrival time and retains the local sequence to help explain the resulting timeline. Investigators should not rearrange accepted events solely to make wall-clock times appear tidy. The original ordering evidence must remain visible even when it reveals a device-time problem.

A device that has not received acknowledgement keeps its pending envelope and an explicit delivery state. A successful connection to the network is not the same as acceptance by the warehouse service. Operators inspect the per-envelope acknowledgement reference before clearing a queue. This prevents a short period of connectivity from being reported as a completed synchronization when the service was unavailable or had rejected part of the submitted data.

## Reconnection and reconciliation

Reconnection begins with a device inventory handshake. The service identifies which sequences it has accepted and which sequences it still needs. The device submits missing envelopes under their existing identities instead of replaying the entire retained history as new work. The reconciliation record includes the compared sequence ranges so that a reviewer can distinguish a genuine gap from a difference between the device's retention window and the server's live queue.

Accepted scans are validated against parcel and station state before they contribute to the movement timeline. An event waiting on a missing predecessor remains visible in a dependency lane. Operators can inspect its reason without editing the receiving station's custody view directly. That preserves a distinction between reconstructing the source history and manufacturing the desired final screen. A repaired timeline should be supported by an accountable sequence of observations.

The reconciler reports missing, duplicate, conflicting, and accepted envelopes separately. These categories answer different questions about device and service behavior. A duplicate may indicate that acknowledgement was lost even though the scan was already accepted. A conflict indicates inconsistent event contents and needs review. Treating both as harmless repetition would hide an input-integrity problem, while treating both as new scans would inflate the apparent number of parcel movements.

Reconciliation runs keep their original input manifests and incomplete entries. A device that disconnects again can resume from the last confirmed checkpoint. The report retains the unsuccessful attempt rather than replacing it with the resumed run's outcome. This gives a later reviewer a truthful account of which sequences were available and which acknowledgements had actually arrived when the operator made a decision about the device's readiness.

## Handover acceptance

A Beta custody handover requires both a receiving-station parcel scan and a recorded seal photograph. The photograph belongs to the handover record and names the parcel identity. A nearby image in a chat thread is not automatically associated with the movement. The service checks the two evidence references together before offering acceptance. This reduces ambiguity when several parcels are processed at the same station during a busy exercise.

The receiving operator must acknowledge custody under their own active station session. An operator who prepared a parcel cannot accept on behalf of a receiver merely because the handover screen is visible. The acknowledgement records the station scope and the operator identity evaluated at that moment. Historical station assignments remain part of the record, but they do not authorize a new acceptance after the operator has changed responsibilities.

Beta starts the receiving team's custody clock at the receiver's acceptance timestamp. The earlier scan timestamp remains an observation time and does not begin that clock. This distinction matters when required evidence arrives in different orders or a handover waits for review. A dashboard that substitutes whichever timestamp is earliest may assign responsibility before the receiver has accepted it. The report therefore preserves each event under its own meaning.

A disputed handover remains open with a classified missing or conflicting evidence reason. The system does not assign acceptance simply because a shift is ending. A reviewer can approve a correction through a separate recorded process, but the correction remains distinguishable from ordinary receiver acknowledgement. This preserves the ability to investigate why custody moved under exceptional circumstances without erasing the incomplete state that prompted the intervention.

## Operational monitoring

The station dashboard separates pending scans, unresolved dependencies, and unaccepted handovers. A small pending queue can coexist with an important custody dispute. Reviewers choose the measure that corresponds to the reported problem rather than using one total as a universal health indicator. They also inspect the oldest unresolved identity, because a stable total can hide one stuck parcel while other parcels continue moving through the station.

Access control is tested independently of movement completeness. An operator assigned to Beta must not obtain another project's parcel history by changing a query parameter. The server derives the permitted scope and applies it inside its scan-selection query. A later display filter is insufficient because it changes which records are shown after candidate selection. A mismatched response is rejected and surfaced as an error for investigation rather than quietly counted as a successful station lookup.

Review reports list every parcel selected for the exercise and identify unresolved states explicitly. A report based only on completed handovers would systematically omit the parcels that need review. The sampling plan is retained with its selection time. Investigators do not repeatedly choose another sample until all entries look complete. If the exercise definition changes, the new sample is reported separately so that the comparison retains an interpretable denominator.

Device retirement has a final synchronization review. The reviewer checks the server's accepted sequences against the device's pending manifest and records any unavailable envelopes. A retired device disappearing from the live device list does not prove that every observation was reconciled. Unresolved records are transferred to an accountable case with their original device identities. This makes the handover to support staff reproducible without requiring the old device to remain operational forever.

## Exercise cases and review notes

In one synthetic case, a parcel appeared at the receiving station before the photograph upload completed. The location view was correct, but the custody workflow remained incomplete. The reviewer preserved that distinction instead of treating the location screen as proof of acceptance. When the missing evidence arrived, the receiver completed the ordinary acknowledgement. The timeline kept both the earlier observation and the later responsibility transition under their own event types.

Another case involved repeated uploads after a radio connection dropped. The server recognized the existing scan identity, returned its acceptance reference, and avoided introducing another movement. The device's pending queue then advanced even though the envelope remained available in retained history. Reviewers used that case to check that a retained envelope is not mistaken for current backlog and that delivery attempts are not counted as separate parcel actions.

A shift handover note identifies unresolved parcels by their stable identities, along with the relevant scan, photograph, and acknowledgement references. The incoming operator can open the same records without relying on a nickname or a screenshot of the previous screen. Free-form comments provide context but do not replace missing structured evidence. A concise case note should explain which state is established and which decision remains open.

Revisions to this fictional handbook apply at a recorded exercise boundary. Old movement records retain the meanings of their event types and timestamps. Comparative retrieval experiments should use the same document revision and question labels across chunking strategies. More chunks or faster splitting alone does not establish that a strategy retrieves the handover condition correctly. The useful check is whether the returned passages include the evidence required to support the question.
