---
id: rb-redis
type: runbook
services: redis-cart, redis-catalog
signals: dependency_unavailable, cache_failure
---
# Runbook: Redis unavailable

## Symptoms
`connection refused` on 6379 from callers; redis pod restarts.

## Mitigation
Check pod status and `maxmemory`; restart or fail over via Sentinel. Callers should degrade
gracefully (empty cart) rather than 500.
