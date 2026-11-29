"""ObservabilityTools implementation that routes every call through the MCP servers."""

from __future__ import annotations

import json
import os
import sys
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from sre.mcp_servers.servers import DOMAINS

_TOOL_DOMAIN = {
    "metric_anomalies": "prometheus",
    "search_logs": "logs",
    "error_traces": "traces",
    "dependencies": "traces",
    "recent_deployments": "deployments",
}


class MCPTools:
    """Use as `async with MCPTools(...) as tools:`.

    All server sessions are opened and closed in the caller's task: anyio cancel scopes must
    exit in the task that entered them, and graph nodes run in their own tasks.
    """

    def __init__(self, scenario: str | None = None):
        self.scenario = scenario
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}

    async def __aenter__(self) -> MCPTools:
        env = dict(os.environ)
        if self.scenario:
            env["SRE_SCENARIO"] = self.scenario
        for domain in DOMAINS:
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "sre.mcp_servers.servers", domain], env=env
            )
            read, write = await self._stack.enter_async_context(stdio_client(params))
            session = await self._stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            self._sessions[domain] = session
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._stack.aclose()

    async def _call(self, tool: str, **kwargs: Any) -> Any:
        if not self._sessions:
            raise RuntimeError("MCPTools must be used as an async context manager")
        session = self._sessions[_TOOL_DOMAIN[tool]]
        result = await session.call_tool(tool, kwargs)
        if result.isError:
            raise RuntimeError(f"MCP tool {tool} failed: {result.content}")
        if getattr(result, "structuredContent", None):
            sc = result.structuredContent
            return sc.get("result", sc)
        items = [json.loads(c.text) for c in result.content if c.type == "text"]
        return items[0] if len(items) == 1 else items

    async def metric_anomalies(self, service: str) -> list[dict[str, Any]]:
        return await self._call("metric_anomalies", service=service)

    async def search_logs(self, service: str, level: str = "ERROR", query: str = "",
                          limit: int = 50) -> list[dict[str, Any]]:
        return await self._call("search_logs", service=service, level=level, query=query, limit=limit)

    async def error_traces(self, service: str, limit: int = 20) -> list[dict[str, Any]]:
        return await self._call("error_traces", service=service, limit=limit)

    async def recent_deployments(self, service: str, window_min: int = 120) -> list[dict[str, Any]]:
        return await self._call("recent_deployments", service=service, window_min=window_min)

    async def dependencies(self, service: str) -> list[str]:
        return await self._call("dependencies", service=service)
