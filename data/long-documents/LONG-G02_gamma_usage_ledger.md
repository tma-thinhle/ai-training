# Gamma usage ledger and reservation accounting

Document ID: LONG-G02
Project ID: GAMMA
Revision: synthetic training edition 1

This fictional Gamma handbook describes a non-monetary usage ledger for software test-rig exercises. The ledger counts training credits used to schedule synthetic workloads; it contains no real prices, payments, or financial obligations. It separates reservation estimates, observed usage, corrections, and admission decisions. Similar words such as budget, closure, and replay appear in other project manuals with different meanings. Retrieval should preserve the specific object and condition named by the question rather than treat every mention of a credit as interchangeable.

## Ledger identities and scope

A ledger entry identifies the project, reservation, workload attempt, meter source, and source interval. Those fields jointly distinguish an observation from a repeated delivery of that observation. A display label supplied by a worker is supplementary context. The collector validates the configured project and meter identity before accepting the entry. This prevents a worker from changing the target ledger by placing another project's identifier in a submitted payload.

The ledger maintains immutable source observations and separate interpreted totals. A correction adds another attributable record rather than rewriting the original observation. Reviewers can therefore explain which input changed and why the current total differs from an earlier report. A historical snapshot remains meaningful under the interpretation used when it was produced. Later corrections do not imply that the old source record silently contained a different value all along.

An accepted delivery acknowledgement means the collector retained an observation. It does not establish that the observation has contributed to a finalized total. Validation, interval reconciliation, and closure are separate stages. The dashboard exposes those stages so that a queued observation is not mistaken for completed accounting. Reviewers investigate the stage relevant to the reported discrepancy instead of treating a healthy transport as proof that the ledger's final interpretation is correct.

Read access is project scoped even when a reviewer can inspect collector health across several workers. Infrastructure visibility does not grant access to every reservation's detailed usage history. The selection query applies the trusted project before ranking or limiting ledger records. A mismatched backend row is surfaced as an error rather than silently removed from a report that has already counted it as a successful result.

## Reservations and admission

Creating a workload reservation records an estimated credit requirement separately from observed usage. The estimate reserves scheduling capacity while the actual workload remains unmeasured. Completing the workload can release the unused part of that reservation, but it does not retroactively turn the estimate into an observation. Reviewers comparing a planning screen with a finalized ledger must identify whether each number represents reserved capacity, measured consumption, or a current derived total.

Gamma pauses admission of new workloads when unreserved capacity falls below 600 training credits. The boundary concerns capacity not already assigned to existing reservations. A large available balance before reservations are applied is insufficient evidence that another workload can be admitted. The scheduler records the capacity calculation used at the decision checkpoint, allowing a reviewer to explain an admission pause without confusing it with a collector outage or a failed workload.

An admission pause leaves running reservations active under their own recorded conditions. It does not cancel accepted work merely to make the planning balance look larger. New proposals remain visible in a pending lane with a classified blocker. Operators can review the outstanding demand without resubmitting each proposal under a different identity. Resubmission would inflate the apparent demand and obscure the relation between the request and its original capacity decision.

Reservation estimates are reviewed against workload classes and source definitions. A changed estimate creates another planning revision rather than rewriting the historical value used at admission. The ledger can therefore compare predicted and observed usage for a stable cohort. If estimates are continuously overwritten with final measurements, the comparison becomes meaningless: it would describe how accurately a system predicts a value that has already been substituted into its supposed prediction.

## Meter observations

The meter emits interval observations with a stable source identity and a declared unit. The collector rejects incompatible units rather than adding unlike quantities into one total. A conversion, when part of the exercise, is a versioned interpretation with an explicit source and target definition. The report preserves both the incoming observation and the interpretation reference. A reviewer should be able to reconstruct how the displayed quantity was derived without relying on a worker's free-form description.

Repeated deliveries with the same interval identity and payload digest are linked to the original acceptance. A changed digest under the same identity becomes a conflict for review. Neither behavior creates another independent workload interval. Operators investigating apparent doubled usage inspect these identities before comparing totals. An increased count of network attempts can indicate lost acknowledgements while the accepted observation set remains unchanged.

Missing observations remain explicit gaps in the interval manifest. The reconciler does not assume zero consumption simply because no meter record arrived. It also does not fill a gap with a neighboring interval's value unless a separately reviewed interpretation permits that behavior for the exercise. The report distinguishes observed, missing, and interpreted quantities so that a clean-looking total cannot conceal the absence of measurement.

Meter timestamps and collector timestamps are retained separately. The former identifies the interval the worker intended to describe; the latter describes when the system received evidence. Delayed transport can produce a later collector event for an earlier source interval. Reviewers use both identities and timestamps when reconstructing the ledger. Sorting solely by arrival time would turn an ordinary delay into an apparent change in the workload's chronological behavior.

## Closure and corrections

Closure selects a stable interval manifest and records the interpretation revision used to calculate its total. Newer observations remain outside that closed snapshot until an explicit correction process considers them. The service retains the closed snapshot identity so that downstream reports can state which ledger view they used. A live dashboard that incorporates later changes is not automatically comparable with a historical report built from that earlier closed snapshot.

Gamma accepts usage corrections for 72 hours after the interval manifest is closed. The window begins at the recorded closure event, not when a worker first started or when a delayed message was received. An eligible correction still needs a reason and a source-observation reference. The time window establishes when the ordinary correction workflow is available; it does not establish that every submitted adjustment is justified by the underlying evidence.

A correction states whether it replaces an invalid observation, resolves a duplicate interpretation, or supplies previously missing evidence. The original record remains available with the correction link. Reviewers do not create a fictitious negative workload to cancel an earlier mistake. That shortcut would blur the distinction between actual work and an accounting interpretation. Keeping correction types explicit makes both aggregate totals and individual cases easier to explain.

Corrections submitted after the ordinary window require a separately reviewed exception case. The case preserves the original closure and arrival times rather than editing them to make the correction appear timely. The final report identifies the exceptional path and its evidence references. This lets an instructor distinguish a justified exception from a silent alteration of historical inputs. All examples remain synthetic and do not represent a policy for real billing systems.

## Reconciliation and reporting

The reconciler compares the expected interval manifest with accepted source identities and their current interpretations. It reports missing intervals, duplicate deliveries, unresolved conflicts, and completed entries separately. A high completion ratio cannot erase an unresolved conflict. Every planned interval remains in the denominator and has an explicit outcome. Reviewers can then reproduce the total and identify which uncertainty remains without selecting only the intervals that happened to arrive cleanly.

Gamma computes unreserved capacity by subtracting both measured consumption and outstanding reservation estimates from the training pool. A reservation contributes its estimate until its completion is reconciled; it is not treated as already measured consumption. The calculation preserves the identities of those components. This matters when an operator sees an admission pause even though the finalized ledger total alone appears well below the pool's nominal capacity.

Comparison reports hold the cohort and interpretation definitions stable. A changed worker implementation can be evaluated against the same selected reservations, while failures and gaps remain visible. A report that selects a different, easier cohort after seeing failures no longer isolates the worker change. The report should describe that altered comparison honestly rather than attribute an improved number to one setting that was changed alongside the sample.

The dashboard separates data freshness from estimated capacity and interpreted consumption. A fresh collector record can still conflict with an existing observation. A stable capacity calculation can still be based on a manifest with missing intervals. Reviewers inspect the supporting identities and classifications rather than treating one green indicator as proof of the entire accounting flow. The display is a route to evidence, not a replacement for it.

## Exercise cases and handover

In one synthetic exercise, a large reservation caused an admission pause before the associated workload produced any measurements. An operator looked only at the closed usage total and thought the scheduler had stopped without cause. The review inspected outstanding estimates alongside measured consumption. The decision was explainable from the preserved planning inputs. The case demonstrates why a reservation and an observation must remain separate even when both are expressed in the same training-credit unit.

Another exercise delivered a correction after its source manifest had already been used by a downstream report. The original report remained associated with its earlier snapshot; a new report described the corrected interpretation. Reviewers could compare the two without pretending that the first report had been generated from inputs it never saw. This separation preserved an honest account of timing and made the effect of the correction observable.

Handover notes identify unresolved interval identities, closure records, interpretation revisions, and pending exception cases. A colleague can inspect the same source observations without needing the outgoing reviewer's browser state. Statements such as totals look right should be supported by stable references and a defined cohort. Free-form explanation is useful, but the structured record determines which inputs and interpretation actually produced the displayed result.

This fictional ledger is designed to support retrieval experiments across distinct sections. Questions about late corrections should retrieve the closure rule, while questions about admission should retrieve the capacity definition and pause condition. Returning this document's introductory paragraph would identify the right source but omit the required evidence. Passage labels therefore complement document IDs when comparing chunk boundaries and the amount of useful context preserved by a retrieval result.
