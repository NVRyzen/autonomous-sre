---
id: rb-rollback
type: runbook
services: payments, checkout, catalog, inventory, auth
signals: bad_deployment, code_bug
---
# Runbook: Rolling back a bad deployment

## When to use
Errors or latency regressions starting within ~60 minutes of a deploy to the failing service.

## Steps
1. Confirm the error originates in the deployed service (trace origin span, new exception type).
2. `deployctl rollback <service> --to <previous_version>`.
3. Watch error rate for 10 minutes; if not recovering, the deploy was not the cause.
