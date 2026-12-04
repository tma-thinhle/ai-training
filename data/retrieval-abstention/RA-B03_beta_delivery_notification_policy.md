# Beta delivery notifications and address changes

Document ID: RA-B03. Project: BETA. Revision: 5. Effective: 2026-12-01.
Scope: fictional order notifications, not Alpha exports.

## Notification attempts

The initial notification attempt is attempt 1. After a failed initial attempt, retries occur 4, 12 and 28 minutes after that initial attempt. At most four total attempts are permitted, including the initial attempt. The retry offsets are measured from the initial attempt, not from the immediately preceding retry.

A provider acknowledgement records that the provider accepted a request. It does not prove that the recipient received or read the notification. An order event, a provider acceptance and a delivery receipt are separate records.

## Address changes

Before a dispatch scan, support may edit the address after customer verification. After a dispatch scan, the shipment desk must approve an address change. Customer verification alone does not remove the post-dispatch approval requirement.

The dispatch scan is a workflow event, not a predicted truck departure time. A request created before the scan but approved after it must use the approval requirements in force at the time of the edit. This policy does not contain a customer's actual address.

## Link lifetimes

A Beta delivery tracking link expires 30 hours after dispatch. A Beta customer export link expires 14 hours after publication. Tracking and export links are different artifacts with different clocks and must not share an inferred expiry.

The export definition intentionally uses the same artifact label as Alpha documentation, but this Beta rule applies only within Beta. A document from another project cannot supply the missing answer to an authorized Alpha request.

## Failure handling

When all permitted notification attempts fail, the operator opens a notification incident and preserves the provider responses. Opening an incident does not prove that a parcel failed to ship. The notification workflow reports communications, while shipment state requires shipment evidence.

The policy does not specify carrier insurance, compensation amounts or SMS vendor pricing. The accompanying incident excerpt is a historical record. It cannot determine today's shipment position, today's notification delivery status or the outcome of an event that occurred after its snapshot.

## Source authority

When incident excerpts disagree, preserve their timestamps and source labels. Unless a correction or precedence rule resolves the disagreement, do not silently select the value that happens to rank first in search results.
