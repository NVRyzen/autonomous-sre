---
id: rb-oom
type: runbook
services: inventory, checkout, payments
signals: memory_leak, pod_restarts
---
# Runbook: OOMKilled / memory leak

## Diagnosis
`kubectl describe pod` shows `OOMKilled`; memory grows monotonically between restarts.
Capture a heap dump before restarting if possible.

## Mitigation
Rolling restart to restore service; roll back if a recent deploy introduced the growth.
