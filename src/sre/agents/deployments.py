"""Deployment inspection agent: correlates recent changes with incident onset."""

from __future__ import annotations

import asyncio

from langchain_core.runnables import RunnableConfig

from sre.agents.common import stamp, tools_from
from sre.agents.state import InvestigationState
from sre.models import Evidence


async def deploy_agent_node(state: InvestigationState, config: RunnableConfig) -> dict:
    tools = tools_from(config)
    services = state["frontier"]
    results = await asyncio.gather(*(tools.recent_deployments(s) for s in services))
    evidence = []
    for rows in results:
        for d in rows:
            # Changes shortly before the incident are far more suspicious than older ones.
            recency = max(0.0, 1 - d["minutes_ago"] / 120)
            is_config = d.get("kind") == "config" or "config" in d.get("change_summary", "").lower()
            evidence.append(Evidence(
                source="deployments",
                service=d["service"],
                summary=(f"{'config change' if is_config else 'deploy'} {d.get('previous_version', '?')}"
                         f" -> {d['version']} {d['minutes_ago']}m ago: {d.get('change_summary', '')}"),
                signal="bad_config" if is_config else "recent_deployment",
                weight=round(0.2 + 0.6 * recency, 3),
                data=d,
            ))
    return {
        "evidence": evidence,
        "timeline": [stamp(state, f"deployments: {len(evidence)} recent changes in {services}")],
    }
