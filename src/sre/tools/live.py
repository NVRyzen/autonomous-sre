"""Live backends: Prometheus, Elasticsearch, Jaeger (OpenTelemetry traces), deploy API."""

from __future__ import annotations

from typing import Any

import httpx

from sre.config import get_settings

# PromQL templates: (current window, baseline window one day earlier)
_METRICS = {
    "error_rate": 'sum(rate(http_requests_total{{service="{s}",code=~"5.."}}[5m]))'
                  ' / sum(rate(http_requests_total{{service="{s}"}}[5m])) * 100',
    "p99_latency_ms": 'histogram_quantile(0.99, sum by (le) (rate('
                      'http_request_duration_seconds_bucket{{service="{s}"}}[5m]))) * 1000',
    "cpu_utilization": 'avg(rate(container_cpu_usage_seconds_total{{service="{s}"}}[5m])) * 100',
    "memory_bytes": 'avg(container_memory_working_set_bytes{{service="{s}"}})',
    "restarts": 'sum(increase(kube_pod_container_status_restarts_total{{service="{s}"}}[15m]))',
}


class LiveTools:
    def __init__(self, timeout: float = 10.0):
        self.cfg = get_settings()
        self.http = httpx.AsyncClient(timeout=timeout)

    async def _prom(self, query: str) -> float | None:
        r = await self.http.get(f"{self.cfg.prometheus_url}/api/v1/query", params={"query": query})
        r.raise_for_status()
        result = r.json()["data"]["result"]
        return float(result[0]["value"][1]) if result else None

    async def metric_anomalies(self, service: str) -> list[dict[str, Any]]:
        out = []
        for name, tmpl in _METRICS.items():
            q = tmpl.format(s=service)
            current = await self._prom(q)
            baseline = await self._prom(f"({q}) offset 1d")
            if current is None or not baseline:
                continue
            ratio = current / baseline
            if ratio >= 1.5 or ratio <= 0.5:
                out.append({"service": service, "metric": name, "baseline": baseline,
                            "current": current, "ratio": round(ratio, 2)})
        return out

    async def search_logs(self, service: str, level: str = "ERROR", query: str = "",
                          limit: int = 50) -> list[dict[str, Any]]:
        must: list[dict[str, Any]] = [
            {"term": {"service.name": service}},
            {"term": {"log.level": level}},
            {"range": {"@timestamp": {"gte": "now-30m"}}},
        ]
        if query:
            must.append({"match": {"message": query}})
        body = {
            "size": 0,
            "query": {"bool": {"must": must}},
            # Group identical messages so agents see patterns, not 10k raw lines.
            "aggs": {"msgs": {"terms": {"field": "message.keyword", "size": limit}}},
        }
        r = await self.http.post(
            f"{self.cfg.elasticsearch_url}/{self.cfg.elasticsearch_index}/_search", json=body
        )
        r.raise_for_status()
        return [
            {"service": service, "level": level, "message": b["key"], "count": b["doc_count"]}
            for b in r.json()["aggregations"]["msgs"]["buckets"]
        ]

    async def error_traces(self, service: str, limit: int = 20) -> list[dict[str, Any]]:
        r = await self.http.get(
            f"{self.cfg.jaeger_url}/api/traces",
            params={"service": service, "tags": '{"error":"true"}', "limit": limit, "lookback": "30m"},
        )
        r.raise_for_status()
        traces = []
        for t in r.json().get("data", []):
            procs = t["processes"]
            spans = []
            for sp in t["spans"]:
                tags = {tg["key"]: tg["value"] for tg in sp.get("tags", [])}
                spans.append({
                    "service": procs[sp["processID"]]["serviceName"],
                    "operation": sp["operationName"],
                    "duration_ms": sp["duration"] / 1000,
                    "error": tags.get("error") in (True, "true"),
                    "error_message": tags.get("otel.status_description", ""),
                })
            traces.append({"trace_id": t["traceID"], "spans": spans})
        return traces

    async def recent_deployments(self, service: str, window_min: int = 120) -> list[dict[str, Any]]:
        r = await self.http.get(
            f"{self.cfg.deploy_api_url}/deployments",
            params={"service": service, "window_min": window_min},
        )
        r.raise_for_status()
        return r.json()

    async def dependencies(self, service: str) -> list[str]:
        r = await self.http.get(f"{self.cfg.jaeger_url}/api/dependencies",
                                params={"endTs": "now", "lookback": 3_600_000})
        r.raise_for_status()
        return sorted({d["child"] for d in r.json().get("data", []) if d["parent"] == service})
