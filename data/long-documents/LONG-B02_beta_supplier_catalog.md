# Beta supplier catalog validation and publication

Document ID: LONG-B02
Project ID: BETA
Revision: synthetic training edition 1

Beta's fictional supplier-catalog service imports item descriptions, package units, identifiers, and availability signals for a warehouse planning exercise. This handbook separates source delivery, validation, quarantine, publication, and rollback. All suppliers, codes, and controls are synthetic. The document intentionally includes several neighboring concepts that use similar language. A successful file upload, a structurally valid record, and an approved published item are different states and require different supporting evidence.

## Feed identity and scope

An import identifies the supplier, project, declared feed revision, and source-file digest. A friendly file name is supplementary information rather than a stable identity. Reusing a file name with different contents produces another import identity. Reviewers compare digests and declared revisions before interpreting a discrepancy. Without those boundaries, a repaired file could accidentally inherit the status of an earlier failed delivery simply because both uploads were called the weekly catalog.

The service derives a supplier's permitted project scope from server-managed configuration. A project column inside an uploaded file cannot broaden that scope. Rows outside the configured project are rejected with a classified reason. The validation report retains their count without exposing their payloads through an ordinary operator view. Reviewers can distinguish a scope problem from a missing field instead of describing every rejected row as a generic formatting error.

Feed delivery and feed parsing have separate outcomes. A storage service may accept a file that the parser cannot interpret. The import record therefore retains both the delivery acknowledgement and parsing result. A green upload indicator is not sufficient evidence that any catalog item was read. Operators first locate the import identity, then inspect the parser's manifest and row classifications to understand what the application actually obtained from the delivered object.

An import manifest records all planned row groups before validation begins. A parser failure leaves unfinished groups visible rather than reducing the total to the groups already read. A corrected import links to the earlier attempt and states whether the source file changed. The original attempt remains part of the history. This allows a reviewer to separate a transport retry from a content correction or a change in the expected feed format.

## Identifier and unit normalization

Catalog identities combine supplier identity with the supplier's item identifier. A similar description from another supplier does not establish that two rows describe the same item. Normalization can remove approved formatting differences, but it cannot invent equivalence from a shared product name. Ambiguous cases remain available for review with both original values. This protects the distinction between harmless presentation differences and changes that could make a warehouse operator select the wrong item.

A Beta item enters unit-change quarantine when its normalized package unit changes without a matching conversion mapping. The rule concerns the unit represented by the item, not a cosmetic change in the supplier's description. The quarantine record preserves the previous normalized unit, incoming unit, and available mapping revision. Reviewers can therefore explain the conflict without relying on which description looked more familiar in the operator interface.

Conversion mappings are separately reviewed artifacts. They name the source unit, target unit, scale, and the revision where the mapping became effective. A reviewer does not type a one-off scale into the import screen merely to clear a blocked row. That shortcut would make the next import difficult to reproduce. The catalog service records which approved mapping was used so that a later discrepancy can be traced to a concrete normalization decision.

Descriptive aliases help users locate items but do not replace stable catalog identities. The search interface may show an alias while the underlying selection still points to the approved supplier-item pair. Reviewers inspecting a reported duplicate must compare identities and normalization history before merging anything. Similar text can represent separate items, while different descriptions can refer to the same approved item. The validation process keeps those questions separate from ordinary text matching.

## Quarantine workflow

Quarantined rows remain outside the published catalog while retaining their source and validation evidence. The operator can inspect the reason and prepare a correction case. The ordinary item-search endpoint does not include those rows merely because the latest import contains them. This ensures that an unreviewed mapping conflict does not become visible as a selectable warehouse item before the review has resolved what quantity or unit the row actually represents.

The quarantine queue groups rows by conflict identity and supplier revision. It does not combine unrelated items solely because they share an error message. A reviewer who resolves one unit mapping can identify which rows depend on that mapping, while rows with different identities remain independently accountable. The report retains the relationship between a review decision and the rows it affected. This is more informative than a single aggregate count of cleared warnings.

Approving a correction does not rewrite the incoming source file. The decision attaches a reviewed interpretation to that source identity and states whether a replacement import is required. The original digest remains available for comparison. Reviewers should be able to reconstruct what the supplier delivered and what the local team decided about it. Collapsing these into one edited row would hide the distinction between an external input and an internal correction.

Unresolved rows remain in the report even when other rows from the same import are published. The completion percentage identifies its denominator and does not treat quarantined rows as if they never existed. A partial publication may be acceptable for the exercise, but that is an explicit outcome with listed exclusions. It is not described as a completely successful import merely because the parser finished reading the source file.

## Publication gates

Beta promotes a corrected catalog item only after two consecutive validated supplier snapshots agree on its normalized unit. The snapshots must carry distinct source identities; replaying the same file is not another independent observation. This rule applies after the correction's review and does not eliminate the need for an approved conversion mapping. The publication record keeps the evidence references used to establish agreement, rather than relying on a live dashboard that may later change.

Publication creates a catalog revision that readers can identify. The revision includes approved rows and explicit exclusions from the selected import set. Consumers keep using the previous revision until the new one is made active. This separation prevents an incomplete background build from appearing as the live catalog. The active-revision switch is recorded independently of the builder's progress so that a reviewer can distinguish readiness from actual availability to warehouse users.

An item removed by a supplier is handled as a withdrawal event, not as an unexplained disappearance from historical revisions. The service preserves enough identity information for old warehouse records to resolve the item they originally selected. Current search can exclude a withdrawn item while an audit can still explain an older movement. Those are different read purposes, and the endpoint's scope and revision must be clear when interpreting the result.

The publication gate verifies access boundaries as well as content checks. An approved item for another project remains ineligible for the current project's active catalog. Filtering after a global top-results limit could allow unrelated items to occupy candidate positions and distort what remains. The catalog selection query therefore applies project and active-revision conditions before ranking or limiting results. A returned row outside those conditions becomes an explicit failure rather than a silently discarded inconvenience.

## Rollback and monitoring

Rollback selects a previously approved catalog revision by stable identity. It does not reconstruct the revision from a list of rows that happen to be visible today. The operator records the reason and confirms which readers have observed the restored revision. A controller acknowledgement only establishes that the switch was accepted. It does not establish that every dependent view has refreshed or that an interrupted reader resumed with the intended revision.

Monitoring separates source-delivery failures, parse failures, validation conflicts, publication outcomes, and reader refresh lag. An increase in quarantined rows can coexist with a healthy parser. A slow reader can coexist with a correctly published revision. These distinctions determine which team should investigate. A generic failure total is useful for alerting, but reviewers need the underlying categories to decide whether the evidence points to a supplier, a mapping decision, or a local delivery problem.

The review sample includes rejected and quarantined inputs alongside published items. Sampling only live rows would make the process appear healthier as more difficult inputs were excluded. The selected identities remain fixed for the exercise and are carried into the report. If a row cannot be inspected, its absence is recorded rather than replaced with an easier example. This keeps the validation outcome comparable across subsequent changes to the import pipeline.

An operator handover lists unresolved item identities, source revisions, mapping references, and the active catalog revision. The incoming reviewer can locate the same evidence without knowing the outgoing person's browser state. A note that the feed looked normal is insufficient because it does not identify which lifecycle stage was observed. Concise, stable references are more useful than an unstructured transcript of every screen visited during the shift.

## Exercise cases and revision history

One synthetic supplier changed an item's descriptive label while leaving its normalized unit unchanged. The parser accepted the format, and identity checks kept the row associated with its prior item. The reviewer treated the description as a presentation change rather than inventing a quantity conversion. Another source changed the represented unit and lacked the required mapping. That row followed quarantine even though its description looked nearly identical to the published item.

A separate exercise replayed a corrected source file several times after an operator lost a connection. The imports were delivery attempts for the same content identity. Reviewers retained the attempts but did not treat them as independent supplier observations. This preserved the meaning of the publication gate. A count of uploaded files would have suggested more evidence than the stable source identities actually provided.

During a rollback exercise, the builder completed a new revision while a downstream reader was still refreshing an older one. The operator reviewed the active-revision switch and reader acknowledgement separately. The final report explained the temporary disagreement instead of rewriting one event time to make the sequence appear simultaneous. The exercise demonstrates why publication, visibility, and historical revision identity must remain distinguishable in both the application and its evidence.

This handbook's rules are fictional and versioned for the benchmark. Later experiments should preserve the source revision and question references while changing a chunking method. The relevant evidence for a unit-change question may be far from the general feed introduction. A retrieval result containing the right document title but only the intake section does not establish that it found the publication condition. Passage-level labels make that difference observable.
