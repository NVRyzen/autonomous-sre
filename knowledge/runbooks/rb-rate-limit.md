---
id: rb-rate-limit
type: runbook
services: stripe-proxy, payments
signals: rate_limited
---
# Runbook: Third-party API rate limiting (HTTP 429)

## Mitigation
1. Confirm 429s at the proxy, not upstream callers.
2. Enable backoff with jitter; reduce retry count.
3. Shed non-critical traffic; contact the provider for a temporary limit increase.
