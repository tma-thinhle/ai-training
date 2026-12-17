# Alpha service access policy

Document ID: RA-A01. Project: ALPHA. Revision: 3. Effective: 2026-12-01.
All names, services and events in this corpus are fictional training data.

## Ordinary access

An ordinary Alpha service lease lasts 16 minutes from issuance. Renewal creates a new lease and immediately invalidates the previous renewal handle. A lease is not an account password, and its duration is not a password rotation interval.

An operator requests ordinary access through the access portal using a named service and a reason. The portal records the requester, service, decision time and lease identifier. This document defines the policy; it is not a live list of active leases.

## Emergency access

Emergency elevation requires approval from both the incident commander and the access duty officer. An emergency grant expires 35 minutes after activation, even if the incident remains open. Neither approver can extend the grant alone.

The requester must attach an incident identifier and a proposed rollback owner before approvals are recorded. A pager acknowledgement is evidence that someone received an alert; it is not an access approval. An incident ticket may contain acknowledgements without containing either required approval.

## Automation identities

| Identity | Permitted task | Interactive login |
| --- | --- | --- |
| orchid-reader | Read release status | Denied |
| orchid-publisher | Publish approved artifacts | Denied |
| orchid-auditor | Export access decision records | Denied |

Automation identities are separate from employee accounts. Permission to publish an artifact does not grant authority to approve an emergency elevation. No employee password rotation interval or per-identity client-library compatibility list is specified in this policy.

## Review records

The access team reviews emergency grants on the next working day. The review records whether both approvals existed before activation and whether the grant expired on time. An approval made after activation must not be rewritten as an earlier decision.

Record retention and the identity of a particular on-call person are outside this document. Role names specify required authority, not a current employee roster. The owner of a related incident may be a different person from either approver.

## Boundaries

This revision applies to Alpha services only. Beta's named approval role is not an Alpha approval role. The accompanying access case ledger is a static snapshot and must not be interpreted as a live authorization service.
