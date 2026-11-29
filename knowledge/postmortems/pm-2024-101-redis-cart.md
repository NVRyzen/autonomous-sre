---
id: pm-2024-101
type: postmortem
services: redis-cart, checkout
signals: dependency_unavailable, cache_failure
---
# Postmortem: Cart Redis primary crash

## Root cause
The redis-cart primary was OOM-killed after `maxmemory` was misconfigured; Sentinel failover
was disabled, so checkout saw `connection refused` on port 6379 until the pod restarted.

## Resolution
Restarted redis-cart, set `maxmemory-policy allkeys-lru`, re-enabled Sentinel.
