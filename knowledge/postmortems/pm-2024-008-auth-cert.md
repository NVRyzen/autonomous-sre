---
id: pm-2024-008
type: postmortem
services: auth, api-gateway
signals: cert_expired
---
# Postmortem: Login outage due to expired mTLS certificate on auth

## Impact
100% of logins failed for 26 minutes.

## Root cause
The internal mTLS certificate for the auth service expired. cert-manager renewal had silently
failed for 30 days because the issuer's credentials were rotated. Gateway saw 503s; auth logged
`x509: certificate has expired or is not yet valid`.

## Resolution
Manually issued a new certificate and fixed issuer credentials.

## Lessons
Alert on certificate expiry < 14 days for every internal service.
