# Beta delivery notifications and address changes

Document ID: LONG-B03
Project ID: BETA
Revision: synthetic training edition 1

This fictional Beta handbook describes delivery notifications, customer acknowledgements, fallback channels, and address-change requests. It separates a message's transport state from a parcel's physical movement and from the customer's authority to request a change. All contacts, parcels, channels, and control values are synthetic. The text is intended for retrieval experiments. It should not be read as a real messaging or carrier policy, and a superficially similar rule in another project does not replace the scope stated here.

## Message and parcel identities

A notification points to a parcel event and has its own message identity. Retrying delivery can create another transport attempt for that message without creating another parcel event. The operator timeline displays the relationship explicitly. A reviewer investigating duplicate messages first checks whether the messages refer to the same event and whether the transport reused the same message identity. Counting visible message bubbles alone cannot establish that the warehouse recorded multiple parcel movements.

The contact record identifies an approved destination and the customer's channel choices. The address displayed in a support note is supplementary information until it is associated with the authenticated contact record. Staff cannot grant project access by replacing that destination. Both the message-selection query and the operator's access check use the parcel's project scope. A contact who can receive a notification is not thereby authorized to inspect every parcel in the project.

Payload construction selects the event fields allowed in the notification template. It does not attach the entire internal parcel history. The template revision is retained with the message so that a reviewer can reconstruct what information was intended to be sent. Later template changes do not rewrite historical messages. If a correction is needed, the new message records its relation to the earlier one and explains which event or presentation detail changed.

The support console distinguishes current customer contact details from the destination used by a historical attempt. A customer can update their contact record after an earlier message was sent. That update does not prove that the old transport reached the new destination. Reviewers inspect the actual destination reference and attempt time when resolving a delivery dispute, keeping current configuration separate from evidence of what happened in the earlier run.

## Primary-channel delivery

The primary notification workflow creates an attempt, submits it to the configured transport, and waits for a classified outcome. An accepted transport request is an intermediate state. It does not prove that the customer read the message or that the parcel reached its destination. The service preserves the transport acknowledgement and customer acknowledgement as separate records. Operators can then investigate which stage is missing without inventing a complete delivery outcome from a single successful request.

The message identifier remains stable across an ordinary retry. The service records the new attempt and its reason instead of generating a different customer-visible business event. This reduces confusion when an external channel acknowledges slowly. A message with changed contents is handled as a correction under a new identity. Reusing the old identity while changing the payload would obscure whether repeated attempts were equivalent or represented a different instruction to the customer.

Channel status is evaluated for each intended recipient. One recipient's acknowledgement does not automatically acknowledge every recipient associated with a shared shipment. The review report retains missing acknowledgements and explicitly excluded recipients. A summary based only on successful deliveries would hide the contacts that still need attention. Support staff should preserve the original recipient manifest when explaining a message outcome, rather than rebuilding the intended audience from whoever replied.

The event timeline keeps application and transport clocks distinguishable. The application records when a message became eligible for submission, while the transport can report its own acceptance or completion time. A delayed callback does not change the original eligibility event. Investigators correlate identities as well as timestamps so that an out-of-order callback is not accidentally attached to another attempt with a similar description.

## Fallback and channel choice

Beta switches to SMS only after push remains unacknowledged for 9 minutes and the customer has opted in. The service evaluates both the acknowledgement state and the current contact choice before creating the fallback attempt. A general channel-outage alert does not by itself authorize messaging a customer through an unapproved channel. The fallback record names the primary message it supplements, preserving the relationship between the delivery paths.

Fallback does not create a second parcel status change. It is another attempt to communicate the existing event. The customer view should not show that the parcel moved again merely because another channel was selected. Reviewers inspect event identities when investigating apparent duplicated updates. This is especially important when a late acknowledgement arrives from the primary channel after fallback has begun and both transports report successful delivery.

The service can stop future attempts after a valid customer acknowledgement, but it retains the history of attempts already submitted. A queued attempt and a submitted attempt have different cancellation possibilities. Operators should record the state observed at the cancellation checkpoint instead of claiming that every transport message was withdrawn. An honest history can contain a late delivery after the application stopped scheduling new work.

The fallback dashboard separates channel availability, customer choice, and application eligibility. A healthy transport can be ineligible because the customer has not approved that channel. A failed transport can remain the configured primary choice while the service waits for another allowed path. These categories guide investigation and should remain visible in the report. A single total labelled delivery errors would not explain which corrective action is justified.

## Address-change intake

An address-change request identifies a parcel, an authenticated requester, and a proposed normalized destination. The original destination remains attached to the parcel until the change is approved and acknowledged by the movement service. A support conversation can explain the reason for a change, but its text is not itself the approved destination record. The operator must preserve the structured request and the evidence of the requester's authority.

Beta accepts an address-change proposal only while the parcel has no dispatch-lock event. The check uses the recorded parcel state, not an operator's estimate of whether a driver has departed. A delayed screen refresh can make the parcel appear editable after the relevant event already exists. The server therefore evaluates the condition again when the proposal is submitted. The recorded outcome includes the parcel-state revision used for that decision.

An eligible proposal is validated for supported destination structure and project scope. Passing those checks places it in the approval workflow; it does not immediately redirect the parcel. The request owner can inspect validation reasons without editing the movement history directly. A rejected proposal retains its original destination and reason so that later support activity can distinguish an invalid proposal from one that was approved but failed during application.

The approved change must carry a carrier acceptance reference before the parcel's active destination is updated. This reference belongs to the specific normalized proposal. A general acknowledgement from a carrier conversation does not satisfy the condition unless it is linked to that proposal identity. The service preserves the acceptance event and the subsequent active-destination update separately so that a partially completed change can be investigated without erasing its state.

## Failure handling and reconciliation

If carrier acceptance arrives but the local update fails, the request remains in an explicit reconciliation lane. Operators do not create another proposal with a slightly different spelling to force progress. They inspect the original accepted proposal and the parcel revision before retrying application. This keeps an approved external decision tied to the state it was intended to modify and avoids creating competing active destinations from a local recovery attempt.

If a dispatch lock appears while a proposal is waiting, the workflow records the new blocker and requests review. Earlier eligibility is not treated as permanent authority over later parcel state. The review explains whether an exceptional process is available for the fictional exercise. It does not rewrite the lock time to make the earlier proposal appear to have completed sooner. Preserving the actual event sequence is essential for an interpretable handover.

Notifications about an address change identify whether the proposal was received, approved, accepted by the carrier, or applied locally. Those messages are distinct from the underlying control events. A delivered approval notice cannot substitute for a missing carrier acceptance reference. Reviewers follow the structured workflow records first, then use message history to explain what the customer or operator had been told at each stage.

Monitoring retains failed and pending changes in the selected sample. A report that evaluates only applied proposals would miss the cases most likely to reveal an integration problem. The report names its parcel and proposal identities so that another reviewer can inspect the same set. When a new sample is needed, its outcome is recorded separately rather than quietly replacing the earlier unsuccessful sample with easier cases.

## Scenarios and revision notes

In a synthetic messaging exercise, a primary-channel acknowledgement arrived after a fallback message had been submitted. The customer saw two notices for one parcel event. The review checked their shared event reference and preserved both transport attempts. It did not invent another movement to explain the visible messages. The useful question was whether each delivery decision used the acknowledgement and contact-choice state available when that decision was made.

A separate address exercise involved an operator reading a stale parcel screen. The screen still offered an edit action, but the server rejected the proposal under the current parcel revision. That rejection established that the control boundary held despite a delayed display. The review tracked the display issue independently. A functioning server guard did not remove the need to explain why the interface offered an action that could no longer succeed.

Handover notes identify unresolved message, parcel, and proposal references and the last confirmed state of each workflow. A phrase such as customer informed is too broad because it does not identify which lifecycle event was communicated or acknowledged. The incoming reviewer needs stable references to the approval, carrier response, and local update. Free-form notes remain useful context, but the structured records establish what is actually complete.

This fictional policy is versioned. Comparisons across implementations should retain the same source edition, contact choices, and question references while changing the intended factor. A search result with the correct parcel vocabulary can still omit the condition governing a redirect or fallback. Passage-level retrieval checks should therefore require the supporting rule, rather than award success solely because the correct handbook title appeared among the returned documents.

Archived exercise evidence keeps message transport attempts separate from parcel-state transitions. This makes an old run interpretable after the live contact record or current parcel display has changed.
