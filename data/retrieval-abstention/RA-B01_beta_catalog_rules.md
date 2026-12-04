# Beta supplier catalogue decision table

Document ID: RA-B01. Project: BETA. Revision: 2. Effective: 2026-12-01.
This document defines validation for fictional supplier catalogues.

## Validation decisions

| Condition in one uploaded catalogue | Required decision |
| --- | --- |
| Currency is missing on any product row | Reject the entire upload |
| SKU appears more than once | Quarantine the entire upload |
| Image caption is missing but all required fields exist | Publish with a warning |
| Currency is present, SKUs are unique and captions exist | Publish normally |

Currency, SKU and product name are required product fields. An image caption is descriptive metadata rather than a required field. The decisions above apply to the complete upload, not just the first problematic row. A warning does not mean that the upload was rejected.

## Priority between decisions

If an upload has both missing currency and duplicate SKUs, rejection takes precedence over quarantine. A reject condition must not be downgraded to a warning merely because other rows are valid. Quarantined uploads are not visible to storefront readers.

After a supplier corrects a rejected or quarantined upload, the replacement is validated as a new upload. A corrected filename alone is not evidence that validation succeeded. The validation report must identify the new upload and its decision.

## Approval roles

The Beta catalogue duty manager approves manual publication after quarantine review. This role has authority in Beta catalogue operations only. It is not an emergency access approver for Alpha, and it does not approve Gamma archive releases.

Supplier onboarding records may name commercial contacts, but those contacts cannot replace the catalogue duty manager's approval. The names of the people currently serving this role are not supplied in this policy.

## What a catalogue does not establish

Catalogue publication makes product descriptions available. It does not reserve warehouse stock, promise a delivery date or prove a supplier's current inventory. No stock counts, supplier office addresses or current staffing rosters are included here.

## Operator workflow

The operator records the upload identifier, affected rows, validation decision and report timestamp. When asking about a warning, specify whether it is a validation warning or a later delivery notification: those labels belong to different Beta workflows and have different consequences.

All decisions are synthetic training rules, not a real merchant agreement. This corpus is a frozen documentation snapshot rather than a running supplier service.
