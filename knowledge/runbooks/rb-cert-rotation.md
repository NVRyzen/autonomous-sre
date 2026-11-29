---
id: rb-cert
type: runbook
services: auth, api-gateway
signals: cert_expired
---
# Runbook: Expired TLS certificate

## Diagnosis
Logs show `x509: certificate has expired`; `openssl s_client -connect host:443` shows notAfter in
the past. Check cert-manager `Certificate` resources for failed renewals.

## Mitigation
Force renewal with `cmctl renew`, or issue manually and restart the workload to reload it.
