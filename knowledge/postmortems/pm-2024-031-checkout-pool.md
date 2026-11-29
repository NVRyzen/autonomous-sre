---
id: pm-2024-031
type: postmortem
services: checkout, postgres-orders
signals: db_pool_exhausted, latency_spike
---
# Postmortem: Checkout outage from Hikari connection pool exhaustion

## Impact
Checkout p99 latency rose above 8s for 41 minutes; 12% of orders failed.

## Root cause
A slow unindexed query on `orders.customer_id` held connections longer than usual. With
`maximumPoolSize=40`, the HikariCP pool in checkout was exhausted and requests waited the
full 30s `connectionTimeout`, surfacing as "Connection is not available, request timed out".

## Resolution
Added the missing index, raised the pool to 60 and lowered the connection timeout to 3s so
requests fail fast instead of queueing.

## Lessons
Alert on `db_connections_in_use / pool_max > 0.9`. Pool exhaustion presents as latency first,
errors second.
