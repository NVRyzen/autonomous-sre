---
id: pm-2023-112
type: postmortem
services: inventory
signals: memory_leak, pod_restarts, memory_growth
---
# Postmortem: Inventory OOMKilled loop from unbounded reservation cache

## Impact
Stock reservations failed intermittently for 2 hours as inventory pods crash-looped.

## Root cause
An in-memory reservation cache had no eviction policy. Heap grew linearly with traffic until
the JVM hit `OutOfMemoryError: Java heap space` and Kubernetes OOMKilled the container.

## Resolution
Rolling restart bought time; a Caffeine cache with a max size and TTL fixed it permanently.

## Lessons
Monotonic memory growth followed by restarts is a leak, not under-provisioning; adding memory
only delays the next crash.
