"""Custom MCP servers exposing observability backends as agent-callable tools.

Run one domain per process (stdio transport):

    python -m sre.mcp_servers.servers prometheus
    python -m sre.mcp_servers.servers logs
    python -m sre.mcp_servers.servers traces
    python -m sre.mcp_servers.servers deployments

They can also be registered with any MCP-capable client (e.g. Claude Code / Claude Desktop).
"""

from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from sre.config import get_settings


def _backend():
    s = get_settings()
    if s.sre_backend == "simulated":
        from sre.tools.simulated import SimulatedTools

        return SimulatedTools.load(os.environ.get("SRE_SCENARIO", s.sre_scenario))
    from sre.tools.live import LiveTools

    return LiveTools()


def build_server(domain: str) -> FastMCP:
    backend = _backend()
    mcp = FastMCP(f"sre-{domain}")

    if domain == "prometheus":

        @mcp.tool()
        async def metric_anomalies(service: str) -> list[dict[str, Any]]:
            """Return metrics for a service (error rate, p99 latency, CPU, memory, restarts)
            whose current value deviates >=1.5x from the same window yesterday."""
            return await backend.metric_anomalies(service)

    elif domain == "logs":

        @mcp.tool()
        async def search_logs(service: str, level: str = "ERROR", query: str = "",
                              limit: int = 50) -> list[dict[str, Any]]:
            """Search the last 30 minutes of logs for a service in Elasticsearch, grouped by
            message with occurrence counts."""
            return await backend.search_logs(service, level, query, limit)

    elif domain == "traces":

        @mcp.tool()
        async def error_traces(service: str, limit: int = 20) -> list[dict[str, Any]]:
            """Return recent OpenTelemetry traces through a service that contain errored spans."""
            return await backend.error_traces(service, limit)

        @mcp.tool()
        async def dependencies(service: str) -> list[str]:
            """List downstream services the given service calls (from the trace dependency graph)."""
            return await backend.dependencies(service)

    elif domain == "deployments":

        @mcp.tool()
        async def recent_deployments(service: str, window_min: int = 120) -> list[dict[str, Any]]:
            """List deployments / config changes to a service within the window."""
            return await backend.recent_deployments(service, window_min)

    else:
        raise ValueError(f"unknown MCP domain: {domain}")
    return mcp


DOMAINS = ("prometheus", "logs", "traces", "deployments")


def main() -> None:
    domain = sys.argv[1] if len(sys.argv) > 1 else "prometheus"
    build_server(domain).run(transport="stdio")


if __name__ == "__main__":
    main()
