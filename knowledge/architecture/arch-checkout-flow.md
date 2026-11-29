---
id: arch-checkout
type: architecture
services: api-gateway, checkout, payments, inventory, postgres-orders, redis-cart, stripe-proxy
signals:
---
# Architecture: Checkout request flow

## Call graph
api-gateway -> checkout -> {payments -> stripe-proxy, inventory -> postgres-inventory,
postgres-orders, redis-cart}. Checkout holds a HikariCP pool (max 40) to postgres-orders.

## Failure behaviour
Checkout has a 30s DB connection timeout and retries payments 3x. Cart reads from redis-cart
are not cached elsewhere, so a Redis outage fails checkout entirely.
