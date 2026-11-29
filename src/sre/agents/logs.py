"""Log analysis agent: clusters error logs and classifies them into cause signals."""

from __future__ import annotations

import asyncio
import math

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp, tools_from
from sre.agents.signals import classify_message
from sre.agents.state import InvestigationState
from sre.models import Evidence


async def log_agent_node(state: InvestigationState, config: RunnableConfig) -> dict:
    tools = tools_from(config)
    services = state["frontier"]
    results = await asyncio.gather(*(tools.search_logs(s, "ERROR") for s in services))
    deps = dict(zip(services, await asyncio.gather(*(tools.dependencies(s) for s in services)),
                    strict=True))
    evidence: list[Evidence] = []
    for rows in results:
        for r in rows:
            count = r.get("count", 1)
            signal = classify_message(r["message"])
            service = r["service"]
            # "connection refused redis-cart:6379" logged by checkout is evidence about
            # redis-cart, not checkout: attribute connectivity errors to the named dependency.
            if signal in ("dependency_unavailable", "dns_failure"):
                named = [d for d in deps.get(service, []) if d in r["message"]]
                if named:
                    service = named[0]
            evidence.append(Evidence(
                source="logs",
                service=service,
                summary=f"{count}x ERROR: {r['message'][:200]}",
                signal=signal,
                weight=min(1.0, 0.3 + 0.15 * math.log10(1 + count)),
                data=r,
            ))
    return {
        "evidence": evidence,
        "timeline": [stamp(state, f"logs: {len(evidence)} error clusters across {services}")],
    }
