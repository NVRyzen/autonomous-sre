---
id: arch-catalog
type: architecture
services: api-gateway, catalog, search, redis-catalog, elasticsearch-catalog
signals:
---
# Architecture: Catalog and search

## Call graph
api-gateway -> catalog -> {search -> elasticsearch-catalog, redis-catalog}. Search runs a
bounded request queue (500) and rejects with "request queue full" when saturated.
Catalog reads feature flags from the config service at startup and on every push.
