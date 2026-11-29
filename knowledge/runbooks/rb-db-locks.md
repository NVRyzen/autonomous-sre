---
id: rb-db-locks
type: runbook
services: postgres-orders, postgres-payments
signals: db_lock_contention
---
# Runbook: Postgres lock contention and deadlocks

## Diagnosis
Query `pg_locks` joined to `pg_stat_activity` to find the blocking PID. Look for migrations or
long transactions holding ACCESS EXCLUSIVE locks.

## Mitigation
`pg_cancel_backend(pid)` on the blocker; pause migrations.
