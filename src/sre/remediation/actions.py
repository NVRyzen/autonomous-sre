"""Remediation action handlers. Every handler that changes state also knows how to undo it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from sre.config import get_settings


class Handler(Protocol):
    async def execute(self, target: str, params: dict[str, Any]) -> dict[str, Any]: ...
    async def rollback(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> None: ...
    async def verify(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> bool: ...


@dataclass
class DeployAPIHandler:
    """Calls the platform's deploy API (e.g. an Argo/K8s wrapper) for a given operation."""

    operation: str
    undo_operation: str | None = None

    async def _post(self, op: str, target: str, params: dict[str, Any]) -> dict[str, Any]:
        s = get_settings()
        if s.sre_remediation_dry_run:
            return {"dry_run": True, "operation": op, "target": target, "params": params}
        async with httpx.AsyncClient(timeout=s.sre_remediation_timeout_s) as c:
            r = await c.post(f"{s.deploy_api_url}/ops/{op}", json={"service": target, **params})
            r.raise_for_status()
            return r.json()

    async def execute(self, target: str, params: dict[str, Any]) -> dict[str, Any]:
        return await self._post(self.operation, target, params)

    async def rollback(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> None:
        if self.undo_operation:
            await self._post(self.undo_operation, target, {"undo_of": result, **params})

    async def verify(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> bool:
        if result.get("dry_run"):
            return True
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{get_settings().deploy_api_url}/health/{target}")
            return r.status_code == 200 and r.json().get("healthy", False)


class PageOncallHandler:
    async def execute(self, target: str, params: dict[str, Any]) -> dict[str, Any]:
        return {"paged": True, "service": target}

    async def rollback(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> None:
        return None

    async def verify(self, target: str, params: dict[str, Any], result: dict[str, Any]) -> bool:
        return True


HANDLERS: dict[str, Handler] = {
    "rollback_deployment": DeployAPIHandler("rollback", undo_operation="rollforward"),
    "rollback_config": DeployAPIHandler("config_revert", undo_operation="config_reapply"),
    "scale_service": DeployAPIHandler("scale", undo_operation="scale_revert"),
    "restart_service": DeployAPIHandler("restart"),
    "page_oncall": PageOncallHandler(),
}
