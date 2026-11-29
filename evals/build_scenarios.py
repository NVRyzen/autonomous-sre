"""Generate the simulated incident scenarios in evals/scenarios/.

Each scenario is a snapshot of telemetry during an incident plus the ground-truth root cause.
Scenarios deliberately include distractors (unrelated deploys, noisy logs, propagated errors
in upstream services) so the RCA has to separate symptoms from causes.

    python evals/build_scenarios.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "scenarios"

TOPOLOGY = {
    "api-gateway": ["checkout", "catalog", "auth"],
    "checkout": ["payments", "inventory", "postgres-orders", "redis-cart"],
    "payments": ["stripe-proxy", "postgres-payments"],
    "inventory": ["postgres-inventory"],
    "catalog": ["search", "redis-catalog"],
    "auth": ["postgres-users"],
    "search": ["elasticsearch-catalog"],
}

# Background noise present in every scenario.
NOISE_LOGS = [
    {"service": "catalog", "level": "ERROR", "message": "image thumbnail not found for sku", "count": 4},
    {"service": "api-gateway", "level": "WARN", "message": "slow client detected", "count": 30},
]


def m(baseline, current):
    return {"baseline": baseline, "current": current}


def span(service, op, ms, error=False, msg=""):
    return {"service": service, "operation": op, "duration_ms": ms, "error": error, "error_message": msg}


def traces(n, chain):
    return [{"trace_id": f"t{i:04d}", "spans": chain} for i in range(n)]


SCENARIOS = {
    "checkout_db_pool_exhaustion": {
        "description": "Checkout's DB connection pool is exhausted after a traffic-driven query slowdown.",
        "alert": {"service": "checkout", "title": "Checkout p99 latency > 5s", "severity": "sev1"},
        "metrics": {
            "checkout": {"p99_latency_ms": m(220, 6400), "error_rate": m(0.4, 9.5),
                         "db_connections_in_use": m(40, 100)},
            "postgres-orders": {"cpu_utilization": m(35, 58)},
        },
        "logs": [
            {"service": "checkout", "level": "ERROR",
             "message": "HikariPool-1 - Connection is not available, request timed out after 30000ms (timeout acquiring connection)",
             "count": 812},
        ],
        "traces": traces(12, [
            span("api-gateway", "POST /checkout", 30010, True, "upstream timeout"),
            span("checkout", "CreateOrder", 30002, True, "pool exhausted"),
        ]),
        "deployments": [
            {"service": "catalog", "version": "v8.1.2", "previous_version": "v8.1.1", "minutes_ago": 35,
             "change_summary": "update product card copy"},
        ],
        "ground_truth": {"service": "checkout", "category": "db_pool_exhausted"},
    },
    "payments_bad_deploy": {
        "description": "A payments release throws NPEs on refunds.",
        "alert": {"service": "checkout", "title": "Checkout 5xx error rate > 5%", "severity": "sev1"},
        "metrics": {
            "checkout": {"error_rate": m(0.3, 7.8)},
            "payments": {"error_rate": m(0.2, 22.0), "p99_latency_ms": m(120, 140)},
        },
        "logs": [
            {"service": "checkout", "level": "ERROR", "message": "payment authorization failed: upstream returned 500", "count": 640},
            {"service": "payments", "level": "ERROR",
             "message": "java.lang.NullPointerException at RefundCalculator.applyPromo(RefundCalculator.java:88)", "count": 655},
        ],
        "traces": traces(10, [
            span("checkout", "CreateOrder", 180, True, "payment failed"),
            span("payments", "Authorize", 90, True, "NullPointerException in RefundCalculator.applyPromo"),
        ]),
        "deployments": [
            {"service": "payments", "version": "v2.4.0", "previous_version": "v2.3.7", "minutes_ago": 12,
             "change_summary": "promo-aware refund calculation"},
            {"service": "catalog", "version": "v8.1.2", "previous_version": "v8.1.1", "minutes_ago": 50,
             "change_summary": "copy changes"},
        ],
        "ground_truth": {"service": "payments", "category": "bad_deployment"},
    },
    "inventory_memory_leak": {
        "description": "Inventory leaks memory in a cache and gets OOM-killed repeatedly.",
        "alert": {"service": "checkout", "title": "Checkout stock reservation failures", "severity": "sev2"},
        "metrics": {
            "checkout": {"error_rate": m(0.3, 2.9)},
            "inventory": {"memory_bytes": m(900e6, 3.9e9), "restarts": m(0.1, 7), "error_rate": m(0.1, 4.2)},
        },
        "logs": [
            {"service": "inventory", "level": "ERROR", "message": "Container killed: OOMKilled (memory limit 4Gi)", "count": 7},
            {"service": "inventory", "level": "ERROR", "message": "java.lang.OutOfMemoryError: Java heap space", "count": 9},
            {"service": "checkout", "level": "ERROR", "message": "reserveStock failed: connection reset by peer", "count": 120},
        ],
        "traces": traces(6, [
            span("checkout", "ReserveStock", 2100, True, "connection reset"),
            span("inventory", "Reserve", 2050, True, "OutOfMemoryError: Java heap space"),
        ]),
        "deployments": [],
        "ground_truth": {"service": "inventory", "category": "memory_leak"},
    },
    "auth_cert_expired": {
        "description": "The auth service's mTLS certificate expired.",
        "alert": {"service": "api-gateway", "title": "Login failures spike", "severity": "sev1"},
        "metrics": {
            "api-gateway": {"error_rate": m(0.5, 31.0)},
            "auth": {"error_rate": m(0.1, 98.0)},
        },
        "logs": [
            {"service": "auth", "level": "ERROR", "message": "tls handshake error: x509: certificate has expired or is not yet valid", "count": 4100},
            {"service": "api-gateway", "level": "ERROR", "message": "auth upstream 503 service unavailable", "count": 3900},
        ],
        "traces": traces(15, [
            span("api-gateway", "POST /login", 12, True, "503 service unavailable"),
            span("auth", "TLS handshake", 3, True, "x509: certificate has expired"),
        ]),
        "deployments": [
            {"service": "api-gateway", "version": "v3.0.9", "previous_version": "v3.0.8", "minutes_ago": 70,
             "change_summary": "bump nginx"},
        ],
        "ground_truth": {"service": "auth", "category": "cert_expired"},
    },
    "stripe_rate_limited": {
        "description": "Stripe proxy is throttled by the provider's rate limit after a retry storm.",
        "alert": {"service": "checkout", "title": "Checkout payment errors", "severity": "sev2"},
        "metrics": {
            "checkout": {"error_rate": m(0.3, 4.4)},
            "payments": {"error_rate": m(0.2, 11.0), "p99_latency_ms": m(150, 2600)},
            "stripe-proxy": {"error_rate": m(0.1, 38.0)},
        },
        "logs": [
            {"service": "payments", "level": "ERROR", "message": "charge failed after 3 retries: upstream error", "count": 420},
            {"service": "stripe-proxy", "level": "ERROR", "message": "upstream responded 429 Too Many Requests (rate limit exceeded)", "count": 1300},
        ],
        "traces": traces(9, [
            span("checkout", "CreateOrder", 2700, True, "payment failed"),
            span("payments", "Charge", 2600, True, "upstream error"),
            span("stripe-proxy", "POST /v1/charges", 40, True, "429 Too Many Requests"),
        ]),
        "deployments": [],
        "ground_truth": {"service": "stripe-proxy", "category": "rate_limited"},
    },
    "catalog_bad_config": {
        "description": "A feature-flag config push points catalog at a nonexistent search endpoint property.",
        "alert": {"service": "api-gateway", "title": "Product pages returning 500", "severity": "sev2"},
        "metrics": {
            "api-gateway": {"error_rate": m(0.5, 6.0)},
            "catalog": {"error_rate": m(0.2, 41.0)},
        },
        "logs": [
            {"service": "catalog", "level": "ERROR", "message": "invalid configuration: unknown property 'search.v2.endpoint'", "count": 2200},
        ],
        "traces": traces(8, [
            span("api-gateway", "GET /product", 8, True, "500"),
            span("catalog", "GetProduct", 5, True, "invalid configuration: unknown property"),
        ]),
        "deployments": [
            {"service": "catalog", "kind": "config", "version": "cfg-412", "previous_version": "cfg-411",
             "minutes_ago": 8, "change_summary": "enable feature flag search_v2"},
        ],
        "ground_truth": {"service": "catalog", "category": "bad_config"},
    },
    "orders_db_lock_contention": {
        "description": "A long-running migration holds locks on the orders table.",
        "alert": {"service": "checkout", "title": "Checkout order creation timeouts", "severity": "sev2"},
        "metrics": {
            "checkout": {"error_rate": m(0.3, 5.1), "p99_latency_ms": m(240, 9100)},
            "postgres-orders": {"p99_latency_ms": m(8, 7400)},
        },
        "logs": [
            {"service": "checkout", "level": "ERROR", "message": "SQLException: Lock wait timeout exceeded; try restarting transaction", "count": 380},
            {"service": "postgres-orders", "level": "ERROR", "message": "ERROR: deadlock detected while updating orders", "count": 44},
        ],
        "traces": traces(7, [
            span("checkout", "CreateOrder", 9000, True, "lock wait timeout"),
            span("postgres-orders", "UPDATE orders", 8900, True, "deadlock detected"),
        ]),
        "deployments": [
            {"service": "checkout", "version": "v5.2.0", "previous_version": "v5.1.9", "minutes_ago": 100,
             "change_summary": "new address validation"},
        ],
        "ground_truth": {"service": "postgres-orders", "category": "db_lock_contention"},
    },
    "redis_cart_down": {
        "description": "The cart Redis node crashed; checkout cannot load carts.",
        "alert": {"service": "checkout", "title": "Checkout cart load errors", "severity": "sev2"},
        "metrics": {
            "checkout": {"error_rate": m(0.3, 18.0)},
            "redis-cart": {"restarts": m(0.0001, 5)},
        },
        "logs": [
            {"service": "checkout", "level": "ERROR", "message": "dial tcp redis-cart:6379: connect: connection refused", "count": 2900},
        ],
        "traces": traces(11, [
            span("checkout", "LoadCart", 3, True, "redis error"),
            span("redis-cart", "GET", 1, True, "ECONNREFUSED"),
        ]),
        "deployments": [
            {"service": "checkout", "version": "v5.2.1", "previous_version": "v5.2.0", "minutes_ago": 55,
             "change_summary": "logging tweaks"},
        ],
        "ground_truth": {"service": "redis-cart", "category": "dependency_unavailable"},
    },
    "search_traffic_surge": {
        "description": "A marketing push triples search traffic beyond provisioned capacity.",
        "alert": {"service": "catalog", "title": "Catalog search latency high", "severity": "sev3"},
        "metrics": {
            "catalog": {"p99_latency_ms": m(300, 4100)},
            "search": {"requests_per_sec": m(800, 3400), "cpu_utilization": m(40, 97),
                       "p99_latency_ms": m(120, 3900)},
        },
        "logs": [
            {"service": "search", "level": "ERROR", "message": "request queue full, rejecting query", "count": 900},
        ],
        "traces": traces(5, [
            span("catalog", "Search", 4000, True, "deadline exceeded"),
            span("search", "Query", 3950, True, "request queue full"),
        ]),
        "deployments": [],
        "ground_truth": {"service": "search", "category": "traffic_surge"},
    },
    "users_disk_full": {
        "description": "The users database volume fills up; writes fail.",
        "alert": {"service": "auth", "title": "Signup failures", "severity": "sev2"},
        "metrics": {
            "auth": {"error_rate": m(0.2, 12.0)},
            "postgres-users": {"disk_used_pct": m(60, 99.9)},
        },
        "logs": [
            {"service": "auth", "level": "ERROR", "message": "insert user failed: database error", "count": 510},
            {"service": "postgres-users", "level": "ERROR", "message": "could not extend file: No space left on device", "count": 515},
        ],
        "traces": traces(6, [
            span("auth", "Signup", 40, True, "database error"),
            span("postgres-users", "INSERT users", 30, True, "No space left on device"),
        ]),
        "deployments": [],
        "ground_truth": {"service": "postgres-users", "category": "disk_full"},
    },
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, sc in SCENARIOS.items():
        sc = {"name": name, "topology": TOPOLOGY, **sc, "logs": sc["logs"] + NOISE_LOGS}
        (OUT / f"{name}.json").write_text(json.dumps(sc, indent=2) + "\n")
    print(f"wrote {len(SCENARIOS)} scenarios to {OUT}")


if __name__ == "__main__":
    main()
