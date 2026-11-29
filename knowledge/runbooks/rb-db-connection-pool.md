---
id: rb-db-pool
type: runbook
services: checkout, payments, inventory
signals: db_pool_exhausted
---
# Runbook: Database connection pool exhaustion

## Symptoms
Rising p99 latency, "Connection is not available, request timed out", "timeout acquiring
connection", `db_connections_in_use` at pool max.

## Diagnosis
1. Check `pg_stat_activity` for long-running queries and idle-in-transaction sessions.
2. Compare pool size against replica count x per-pod pool vs `max_connections`.

## Mitigation
1. Scale the service horizontally only if the database has connection headroom.
2. Kill long-running queries; rolling-restart pods to release leaked connections.
3. Lower `connectionTimeout` so callers fail fast.
