# Alpha release gates and restoration policy

Document ID: RA-A03. Project: ALPHA. Revision: 4. Effective: 2026-12-01.
This is synthetic policy for the fictional Orchid application.

## Current release gate

For releases on or after 2026-12-01, the initial canary receives 4 percent of eligible traffic. Canary observation must last at least 18 minutes before expansion. Both statements are requirements, not a record that a particular release has met them.

If the canary error rate exceeds 1.2 percent for three consecutive two-minute windows, the release controller must pause expansion. The comparison is strictly greater than 1.2 percent; equality alone does not meet the error-rate condition. A high error rate in only one window is insufficient for this particular pause rule.

## Rollback and restoration

A production rollback requires a release captain's approval and a verified restore point. A successful canary does not remove either requirement. A restore point marked unverified is not acceptable, even when the captain has approved the action.

The rollback worker records the selected restore point, decision time and artifact digest. A monitoring alert asks the operator to investigate; it does not approve rollback. This document does not specify a maximum rollback completion time.

## Link lifetimes

An Alpha diagnostic bundle link expires 9 hours after publication. An Alpha customer export link expires 21 hours after publication. The two links expose different artifacts and must not share a default expiry just because both are described as download links.

The diagnostic bundle contains release traces and controller events. The customer export contains a requested data snapshot. These definitions identify the artifact type but do not provide live publication timestamps or a catalogue of currently active URLs.

## Applicability

Revision 4 replaces the previous canary percentage and observation duration from its effective date. Historical releases must be interpreted using the policy in force on their release date. The archived change record preserves the older numbers for historical analysis.

The current policy does not predict next month's traffic, report today's deployment outcome or define Beta release controls. An operator asking about a specific deployment needs the corresponding dated deployment record as well as this policy.
