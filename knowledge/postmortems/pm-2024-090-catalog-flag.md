---
id: pm-2024-090
type: postmortem
services: catalog
signals: bad_config
---
# Postmortem: Catalog 500s after feature flag configuration push

## Impact
Product pages returned 500 for 14 minutes.

## Root cause
A config push enabling a feature flag referenced a property that the running catalog version
did not know about, causing "invalid configuration: unknown property" on every request.

## Resolution
Reverted the config revision. Config pushes now validate against the deployed schema.
