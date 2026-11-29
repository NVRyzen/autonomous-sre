"""The tool surface agents use to inspect production.

The same interface is served three ways:
  * SimulatedTools  - replays a scenario fixture (evals, tests, demos)
  * LiveTools       - Prometheus / Elasticsearch / Jaeger / deploy API over HTTP
  * MCPTools        - calls the above through MCP servers over stdio
"""

from __future__ import annotations

from typing import Any, Protocol


class ObservabilityTools(Protocol):
    async def metric_anomalies(self, service: str) -> list[dict[str, Any]]:
        """Metrics for `service` whose current value deviates from baseline."""
        ...

    async def search_logs(
        self, service: str, level: str = "ERROR", query: str = "", limit: int = 50
    ) -> list[dict[str, Any]]:
        ...

    async def error_traces(self, service: str, limit: int = 20) -> list[dict[str, Any]]:
        """Recent traces through `service` that contain at least one errored span."""
        ...

    async def recent_deployments(self, service: str, window_min: int = 120) -> list[dict[str, Any]]:
        ...

    async def dependencies(self, service: str) -> list[str]:
        """Downstream services `service` calls."""
        ...


def get_tools(scenario: str | None = None) -> ObservabilityTools:
    from sre.config import get_settings

    s = get_settings()
    if s.sre_tool_transport == "mcp":
        from sre.tools.mcp_client import MCPTools

        return MCPTools(scenario=scenario)
    if s.sre_backend == "simulated":
        from sre.tools.simulated import SimulatedTools

        return SimulatedTools.load(scenario or s.sre_scenario)
    from sre.tools.live import LiveTools

    return LiveTools()
