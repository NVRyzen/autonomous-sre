---
id: rb-disk-full
type: runbook
services: postgres-users, postgres-orders, elasticsearch-catalog
signals: disk_full
---
# Runbook: Database volume out of space

## Symptoms
"No space left on device", "could not extend file", writes failing while reads succeed.

## Mitigation
Expand the PVC (`kubectl patch pvc ... storage`), remove old WAL / log files, check for
runaway tables or replication slots retaining WAL.
