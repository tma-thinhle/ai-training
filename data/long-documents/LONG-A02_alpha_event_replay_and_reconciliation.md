# Alpha event replay and reconciliation

Document ID: LONG-A02
Project ID: ALPHA
Revision: synthetic training edition 1

Alpha's fictional activity stream carries planning changes from the command service to projections used by dashboards and audit views. This document explains duplicate handling, delayed delivery, controlled replay, and reconciliation. It is deliberately separate from the identity handbook: a caller's access lease and an event's delivery state are different objects. All examples and operational rules are synthetic. The purpose is to provide enough distinct context that retrieval must locate a relevant section rather than return one repeated project summary.

The stream stores commands, accepted events, delivery attempts, and projection acknowledgements as different records. A retry may create another delivery attempt without creating another accepted event. A projection can be behind even when the command service is healthy. Reviewers should identify the object named by a dashboard before interpreting its count. Comparing an attempt count with an accepted-event count produces a discrepancy by definition, even when the stream is behaving exactly as intended.

## Event identity and duplicate handling

Alpha retains event deduplication keys for 96 hours after the first accepted delivery. A key identifies the project, producing service, and event identifier together. Reusing a service-local identifier in another project does not make the two events interchangeable. The accepted event's payload digest is stored with the key so that a repeated identifier with a different body becomes a conflict for review instead of silently replacing the earlier accepted change.

A duplicate is acknowledged with a reference to the original acceptance record. Consumers can therefore recognize that the transport succeeded while no new state change was introduced. The acknowledgement must not be displayed as a second business action in the operator timeline. When investigating a report of repeated updates, reviewers compare acceptance identifiers and payload digests before counting transport attempts. This distinguishes harmless delivery repetition from two genuinely different changes that happen to look similar on screen.

The key store is a delivery safeguard, not a historical event archive. Once a key is no longer retained, reconstruction relies on the immutable event journal and projection state. Operations teams should not conclude that a missing current key proves an event was never accepted. They also should not use a fresh transport identifier as a shortcut around a payload conflict. The conflict record exists so that a reviewer can decide which change the producer actually intended.

## Ordering and delayed arrivals

Each event carries a producer sequence and an accepted timestamp. The sequence describes a producer's intended ordering; the timestamp describes acceptance by the stream. These values answer different questions when clocks drift or a device reconnects. A late timestamp cannot rewrite a previous producer sequence, and an earlier sequence cannot be used to invent a different acceptance time. Projection workers retain both so that an audit can explain why a particular state was visible at a particular moment.

Delayed events are routed through the same validation rules as immediately delivered events. The worker checks the target entity, project scope, and predecessor state before applying an update. If the predecessor state is missing, the event waits in a dependency lane rather than bypassing validation. Operators can inspect the dependency without manually editing the projection. This preserves the ability to distinguish a transport delay from a broken producer history or an invalid business transition.

The dashboard's delivery-lag chart measures the age of the oldest unacknowledged event, not the average age of all stored journal entries. Historical journal retention therefore does not automatically imply current backlog. Incident reviewers compare lag with acknowledgement progress and the dependency lane. A growing journal can be normal during active use, whereas an unchanged oldest-event marker can indicate a stalled consumer even when the total pending count remains small.

## Controlled replay preparation

Replay begins from an approved journal range associated with a named reconciliation case. The range is defined by acceptance identifiers and project scope, rather than a screenshot of a dashboard. The operator records the projection version that will receive the replay and takes a count of acknowledged entities before beginning. These facts make the result interpretable later. A replay without a stable input range cannot establish whether a changed count came from recovery work or concurrent production traffic.

An Alpha replay submission contains at most 250 events per batch. Batches carry a stable replay identifier and an ordered list of original acceptance references. The consumer still evaluates duplicate and predecessor rules for each event. The batch envelope grants no permission to change event bodies or apply an update to a different project. An operator who needs to repair a body opens a separate correction case rather than disguising the repair as ordinary replay.

The operator first inspects the planned range and excludes journal records that are already marked as withdrawn corrections. Exclusion is explicit in the case record, with a reason linked to the correction. Silent removal of inconvenient records would make the final counts difficult to interpret. The resulting batch manifest is retained with the run so that another reviewer can reproduce the intended inputs without depending on the order in which an interactive console happened to display them.

## Replay execution and stopping rules

The worker reports transport acceptance separately from projection acknowledgement. A batch can be received while individual events still wait for dependency checks. The console presents those states separately so that an operator cannot mistake a successful upload for completed reconciliation. Work proceeds only after the preceding batch has a recorded outcome. Launching many concurrent batches may hide the first failure behind a large collection of pending work and makes the preserved ordering harder to inspect.

Alpha pauses replay after four consecutive monitoring intervals show an oldest-event lag greater than 18 minutes. A pause preserves the remaining manifest and the last completed acceptance reference. It does not discard events or declare the projection repaired. The operator investigates the consumer and dependency lane before resuming. Normal traffic continues under its own admission rules; the pause controls replay pressure and should not be interpreted as a global shutdown of the command service.

A failed replay event retains its original journal identity and gains a failure classification for the current attempt. It is not transformed into a new business action merely because the attempt occurred later. If a retry is approved, the reviewer links it to the same reconciliation case and records what changed between attempts. Repeating an unchanged operation without understanding the failure can produce extra activity while leaving the underlying projection problem untouched.

## Reconciliation evidence

The case report compares expected entity transitions with observed projection acknowledgements. It also lists events that were already applied, events still waiting for predecessors, and events rejected by validation. These groups must remain visible even when the overall success ratio looks high. A report that excludes rejected events from its denominator can appear healthier as more events fail. Reviewers therefore retain the full planned manifest and show a reason for every unresolved entry.

Counts alone do not establish content correctness. Two projections may contain the same number of entities while disagreeing about which versions are current. The reconciliation sample includes entity identifiers and state digests from the approved journal range. Operators check those values against the projection's acknowledgement records before closing the case. The sample is selected independently of the eventual outcome; it is not adjusted afterward to contain only entities that happened to reconcile cleanly.

The review also distinguishes project isolation from successful recovery. A perfectly reconstructed entity in an unauthorized project is still an invalid result for the run. Both the batch query and the acknowledgement query include project scope. An application-side guard rejects inconsistent responses rather than silently filtering them after the report has counted them. This makes an isolation defect visible as a failure instead of allowing a clean-looking report to hide an incorrect candidate set.

## Worked exercise and revision handling

In one synthetic exercise, a delayed producer sent an event that the projection had already applied. The extra delivery attempt appeared on the lag dashboard and was initially reported as a second update. Reviewers followed the original acceptance reference and found a duplicate acknowledgement. They corrected the interpretation of the attempt count without changing the accepted journal. This preserved a truthful history of the transport problem while avoiding an invented duplicate business operation.

Another exercise started with a healthy command service and a blocked predecessor in the consumer. Increasing producer throughput did not advance the oldest pending marker. The operator paused the recovery pressure, inspected the dependency lane, and repaired the missing predecessor through its own reviewed process. The remaining replay then continued from the saved manifest position. The case illustrates why progress evidence must describe the target projection rather than an unrelated service's health indicator.

Changes to replay policy are recorded as a new revision with an effective run boundary. A run keeps the settings it began with unless a reviewer explicitly records a migration decision. Historical reports are not rewritten under later limits. This preserves the meaning of old stopping decisions and allows comparative testing of different recovery settings. The exercise data in this document remains fictional and must not be used as operating policy for a real event platform.

## Comparing recovery runs

A recovery comparison identifies the same input journal range, projection revision, and expected entity transitions on both sides. Merely running two workers on similarly named cases is insufficient. If the first run repairs part of the projection, a later run starts from a different state unless the exercise restores a defined checkpoint. The report must account for that change. Otherwise, the second worker may look faster because it inherited already-completed work rather than because its own processing improved.

Timing measurements state which stages were included. Preparing a manifest, waiting for a dependency, delivering events, and checking acknowledgements can contribute differently to elapsed time. A worker-only duration should not be compared with an end-to-end duration as if they measured the same activity. Reviewers retain the stage definitions with each observation. A single timed run is also an observation of that exercise's conditions, not a general guarantee about throughput under every backlog or project mix.

The comparison keeps expected outcomes fixed before inspecting results. An event that fails on one worker remains part of the case, even if the other worker succeeds. Reviewers examine the corresponding entity identities and failure categories. They do not redefine relevance or change the expected projection afterward solely to make a preferred worker appear better. A disagreement may reveal an implementation defect, an incomplete reference case, or an ambiguity that requires a separate review rather than silent adjustment.

The final explanation connects each conclusion to the evidence that supports it. A matched state digest establishes agreement for the inspected entity and revision. An explicit denied cross-project selection establishes that tested boundary. Neither fact alone proves the recovery algorithm correct for an unseen journal history. Reports preserve that distinction so that later readers can reuse the evidence without inheriting an unjustified claim. The purpose of this fixture is to make those relationships retrievable across a longer, multi-topic document.
