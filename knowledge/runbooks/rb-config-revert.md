---
id: rb-config-revert
type: runbook
services: catalog, checkout, payments
signals: bad_config
---
# Runbook: Reverting a configuration or feature flag change

## Steps
1. Find the config revision applied before the error onset (`configctl history <service>`).
2. `configctl revert <service> --to <previous_revision>`.
3. Errors such as "invalid configuration" or "unknown property" should clear immediately.
