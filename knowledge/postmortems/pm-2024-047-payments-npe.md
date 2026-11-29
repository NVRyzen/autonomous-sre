---
id: pm-2024-047
type: postmortem
services: payments, checkout
signals: bad_deployment, code_bug, error_rate_spike
---
# Postmortem: Payments release v2.1.0 NullPointerException on refunds

## Impact
22% of payment authorizations failed for 18 minutes; checkout showed elevated 5xx.

## Root cause
Release v2.1.0 dereferenced an optional promo field without a null check. The canary stage
was skipped because the deploy was marked as a hotfix.

## Resolution
Rolled back to v2.0.9. Mandatory canary for payments enforced in the pipeline.

## Lessons
When errors start within minutes of a deploy to the failing service, rollback first and debug
later.
