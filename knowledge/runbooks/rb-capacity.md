---
id: rb-capacity
type: runbook
services: search, catalog, checkout
signals: traffic_surge, cpu_saturation
---
# Runbook: Traffic surge / capacity exhaustion

## Symptoms
Requests per second well above baseline, CPU near 100%, queue-full rejections.

## Mitigation
Scale out the saturated service (HPA max may need raising); enable load shedding for
low-priority traffic; check with marketing for planned campaigns.
