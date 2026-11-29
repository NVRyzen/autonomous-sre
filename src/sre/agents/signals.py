"""Normalized signal taxonomy shared by all agents.

Symptoms describe *what* is wrong (latency, errors). Causes describe *why*. RCA ranks causes;
symptoms only help localize which service is affected.
"""

from __future__ import annotations

import re

SYMPTOMS = {"error_rate_spike", "latency_spike", "cpu_saturation", "memory_growth",
            "pod_restarts", "throughput_drop", "recent_deployment", "unclassified_error"}

CAUSES = {
    "bad_deployment": "A recent deployment introduced a regression",
    "bad_config": "A configuration / feature-flag change broke the service",
    "db_pool_exhausted": "Database connection pool exhaustion",
    "db_lock_contention": "Database lock contention / deadlocks",
    "memory_leak": "Memory leak leading to OOM kills",
    "dependency_unavailable": "A downstream dependency is down or refusing connections",
    "cert_expired": "Expired or invalid TLS certificate",
    "dns_failure": "DNS resolution failure",
    "rate_limited": "Throttled by an upstream / third-party rate limit",
    "disk_full": "Disk / volume out of space",
    "cache_failure": "Cache cluster failure causing load amplification",
    "traffic_surge": "Traffic surge beyond provisioned capacity",
    "code_bug": "Application exception in service code",
}

METRIC_SIGNALS = {
    "error_rate": "error_rate_spike",
    "p99_latency_ms": "latency_spike",
    "cpu_utilization": "cpu_saturation",
    "memory_bytes": "memory_growth",
    "restarts": "pod_restarts",
    "requests_per_sec": "traffic_surge",
    "db_connections_in_use": "db_pool_exhausted",
    "disk_used_pct": "disk_full",
    "cache_hit_ratio": "cache_failure",
}

_LOG_PATTERNS: list[tuple[str, str]] = [
    (r"connection pool|pool exhausted|timeout acquiring connection|too many clients", "db_pool_exhausted"),
    (r"deadlock|lock wait timeout|could not obtain lock", "db_lock_contention"),
    (r"outofmemory|oomkilled|heap space|memory limit", "memory_leak"),
    (r"x509|certificate|tls handshake|ssl", "cert_expired"),
    (r"no such host|dns|name resolution", "dns_failure"),
    (r"connection refused|econnrefused|unavailable|503 service", "dependency_unavailable"),
    (r"\b429\b|rate limit|throttl", "rate_limited"),
    (r"no space left|disk full|volume full", "disk_full"),
    (r"redis|cache cluster|cache unavailable", "cache_failure"),
    (r"invalid config|missing env|configuration error|feature flag|unknown property", "bad_config"),
    (r"nullpointer|keyerror|typeerror|attributeerror|undefined is not|panic:|indexerror|"
     r"unhandled exception|serializ", "code_bug"),
]


def classify_message(msg: str) -> str:
    m = msg.lower()
    for pattern, signal in _LOG_PATTERNS:
        if re.search(pattern, m):
            return signal
    return "unclassified_error"
