---
id: pm-2023-140
type: postmortem
services: postgres-orders, checkout
signals: db_lock_contention
---
# Postmortem: Order creation timeouts from migration lock contention

## Root cause
An online schema migration took an ACCESS EXCLUSIVE lock on `orders` during peak traffic.
Checkout transactions hit "Lock wait timeout exceeded" and postgres reported deadlocks.

## Resolution
Cancelled the migration backend (`pg_cancel_backend`). Migrations now run with
`lock_timeout` set and only in the maintenance window.
